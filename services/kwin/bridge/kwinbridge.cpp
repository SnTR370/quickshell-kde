#include "dbusbudget.h"
#include "kwinbridge.h"

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QDBusReply>
#include <QCryptographicHash>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRandomGenerator>
#include <QTimer>
#include <QVariantList>

#include <sys/stat.h>

namespace {
constexpr const char *kObjectPath = "/org/quickshell/kwinbridge";
constexpr const char *kKWinService = "org.kde.KWin";
constexpr const char *kScriptingPath = "/Scripting";
constexpr const char *kScriptingIface = "org.kde.kwin.Scripting";
constexpr const char *kScriptIface = "org.kde.kwin.Script";
// Per-call ceiling for every KWin D-Bus call (AB-003 K1). These calls run on
// the GUI thread, so they are also bounded as a SEQUENCE by kLoadBudgetMs:
// three sequential calls at 2 s each would still freeze the shell for 6 s.
constexpr int kDbusTimeoutMs = 2000;
// Ceiling for the whole unload -> loadScript -> run sequence, and for stop()'s
// single unload call the same per-call ceiling applies.
constexpr int kLoadBudgetMs = 4000;
// K5: how long a successfully loaded script gets to deliver its first valid
// current-generation snapshot before the stream is declared unusable.
constexpr int kSnapshotArrivalMs = 3000;
// Reload backoff: doubles per scheduled attempt, resets ONLY on accepted
// records (healthy traffic), never on a bare successful load (AB-003 K2).
constexpr int kReloadBackoffMinMs = 200;
constexpr int kReloadBackoffMaxMs = 5000;
constexpr int kMaxPayloadBytes = 2 * 1024 * 1024;
constexpr int kMaxPendingRecords = 4096;

// Protocol implemented by THIS plugin, substituted into the script template
// as __PLUGIN_PROTOCOL__. 1 = v1 record types only (snapshot/update/remove/
// desktop); 2 = additionally accepts standalone "active"/"output" records.
// A plugin built before this token existed does not substitute it, so the
// script reads the identifier as undefined and sends v1 records only — an
// old plugin therefore never receives (and never rejects, consuming a
// sequence number) a record type it does not know.
constexpr int kPluginProtocol = 2;

// Synchronous, introspection-free D-Bus call (AB-003 K1).
//
// QDBusInterface's constructor resolves the remote interface with an implicit
// synchronous Introspect, and that call is NOT covered by setTimeout() (which
// only applies to subsequent method calls). QDBusMessage::createMethodCall()
// performs no introspection at all, so the returned message's round trip is
// the only blocking work and it is bounded by timeoutMs.
//
// Honest bound: this makes each call provably bounded and the load SEQUENCE
// bounded by kLoadBudgetMs; it does not make the total smaller than the
// largest single in-flight call already started, and the GUI thread is still
// blocked for that duration. A non-blocking lifecycle would need
// asyncCall + QDBusPendingCallWatcher chaining, which is a broader change
// (see docs/development/AB003_KWIN_BRIDGE_RELIABILITY_REPORT.md).
QDBusMessage boundedKWinCall(const QDBusConnection &bus, const QString &path,
                             const QString &interface, const QString &method,
                             const QVariantList &args, int timeoutMs)
{
    QDBusMessage call = QDBusMessage::createMethodCall(
        QString::fromLatin1(kKWinService), path, interface, method);
    call.setArguments(args);
    return bus.call(call, QDBus::Block, timeoutMs);
}

QString hashHex(const QString &source)
{
    return QString::fromLatin1(
        QCryptographicHash::hash(source.toUtf8(), QCryptographicHash::Sha256).toHex().left(8));
}
} // namespace

KWinEventBridge::KWinEventBridge(QObject *parent)
    : QObject(parent)
{
    m_flushTimer = new QTimer(this);
    m_flushTimer->setSingleShot(true);
    m_flushTimer->setInterval(0);
    connect(m_flushTimer, &QTimer::timeout, this, &KWinEventBridge::flushPending);

    m_reloadTimer = new QTimer(this);
    m_reloadTimer->setSingleShot(true);
    connect(m_reloadTimer, &QTimer::timeout, this, &KWinEventBridge::reloadNow);

    // One-shot arrival deadline for the snapshot of the current generation
    // (AB-003 K5). Single-shot and cancelled on arrival/reset, so reload
    // cycles can never accumulate retry timers.
    m_snapshotTimer = new QTimer(this);
    m_snapshotTimer->setSingleShot(true);
    connect(m_snapshotTimer, &QTimer::timeout, this,
            &KWinEventBridge::handleSnapshotDeadline);

    m_ownerWatcher = new QDBusServiceWatcher(
        kKWinService, QDBusConnection::sessionBus(),
        QDBusServiceWatcher::WatchForOwnerChange, this);
    connect(m_ownerWatcher, &QDBusServiceWatcher::serviceOwnerChanged,
            this, &KWinEventBridge::handleKWinOwnerChanged);
}

KWinEventBridge::~KWinEventBridge()
{
    stop();
}

bool KWinEventBridge::start(const QString &scriptTemplatePath)
{
    if (m_active)
        return true;

    m_templatePath = QFileInfo(scriptTemplatePath).canonicalFilePath();
    if (m_templatePath.isEmpty() || !QFileInfo(m_templatePath).isReadable()) {
        qWarning() << "KWinEventBridge: script template not readable:" << scriptTemplatePath;
        return false;
    }

    // Stable per-checkout identity: orphans left in KWin by a crashed shell are
    // positively identified and unloaded on the next start.
    m_pluginName = QStringLiteral("quickshell-kwineventbridge-") + hashHex(m_templatePath);

    // Private runtime dir (0700) for the generated script instance.
    const QString runtimeBase =
        QDir(qEnvironmentVariable("XDG_RUNTIME_DIR", QDir::tempPath()))
            .filePath(QStringLiteral("quickshell-kwin-bridge"));
    const QString instanceDir = QDir(runtimeBase).filePath(m_pluginName);
    if (!QDir().mkpath(instanceDir)) {
        qWarning() << "KWinEventBridge: cannot create runtime dir:" << instanceDir;
        return false;
    }
    ::chmod(QFile::encodeName(instanceDir).constData(), 0700);
    m_scriptPath = QDir(instanceDir).filePath(QStringLiteral("bridge.js"));

    // Bus endpoint: deterministic name per checkout (so a stale script from a
    // crashed shell cannot deliver to a different instance), collision-suffixed
    // if a second Quickshell from the same checkout is running.
    // The "g" prefix is REQUIRED: D-Bus well-known-name elements may not
    // begin with a digit, and the hex hash can start with one (which made
    // registerService reject the raw hash name outright).
    QDBusConnection bus = QDBusConnection::sessionBus();
    const QString baseName = QStringLiteral("org.quickshell.kwineventbridge.g") + hashHex(m_templatePath);
    m_busName = baseName;
    for (int attempt = 2; !bus.registerService(m_busName); ++attempt) {
        if (attempt > 8) {
            qWarning() << "KWinEventBridge: cannot register bus service" << m_busName
                       << "-" << bus.lastError().message();
            return false;
        }
        m_busName = baseName + QString::number(attempt);
    }
    if (!bus.registerObject(QLatin1String(kObjectPath), this,
                            QDBusConnection::ExportScriptableSlots)) {
        qWarning() << "KWinEventBridge: cannot register object" << kObjectPath
                   << "-" << bus.lastError().message();
        bus.unregisterService(m_busName);
        return false;
    }

    m_active = true;
    emit busNameChanged();
    emit activeChanged();

    // Current KWin owner; the watcher covers later changes.
    const QDBusReply<QString> owner =
        bus.interface()->serviceOwner(QLatin1String(kKWinService));
    m_kwinOwner = (owner.isValid() && !owner.value().isEmpty()) ? owner.value() : QString();
    setConnected(!m_kwinOwner.isEmpty());

    reloadNow(); // assigns a fresh generation, writes the script, loads it
    if (!m_connected)
        return true; // deferred: the owner watcher reloads when KWin appears
    if (!m_scriptLoaded) {
        scheduleReload();
    }
    return true;
}

void KWinEventBridge::stop()
{
    if (!m_active)
        return;

    m_reloadTimer->stop();
    m_snapshotTimer->stop();
    m_reloadQueued = false;
    resetStreamState(); // also invalidates snapshot readiness

    // Cleanup ownership is INDEPENDENT of readiness (AB-003 R4): KWin can hold
    // a script registered under our stable plugin name even when the load never
    // completed (loadScript accepted, then run failed or timed out), and that
    // obligation outlives the readiness flags. Gating the unload on `scriptLoaded`
    // left such a partial load resident in the compositor until the next shell
    // start. We only ever unload our own stable m_pluginName, never a name we
    // do not own, so unrelated scripts are untouched.
    if (m_scriptRegisteredInKWin && m_connected) {
        const QDBusMessage unloaded = boundedKWinCall(
            QDBusConnection::sessionBus(), QLatin1String(kScriptingPath),
            QLatin1String(kScriptingIface), QStringLiteral("unloadScript"),
            {m_pluginName}, kDbusTimeoutMs);
        if (unloaded.type() == QDBusMessage::ReplyMessage)
            m_scriptRegisteredInKWin = false;
        // On error/timeout the obligation is kept: something may still be
        // registered, and the flag (not the readiness state) is the record of
        // that fact. stop() is terminal for this instance; the next start()
        // unloads by plugin name before loading anyway.
    }
    setScriptLoaded(false);

    QDBusConnection bus = QDBusConnection::sessionBus();
    bus.unregisterObject(QLatin1String(kObjectPath));
    bus.unregisterService(m_busName);
    QFile::remove(m_scriptPath);

    m_active = false;
    emit activeChanged();
}

QString KWinEventBridge::record(const QString &payload)
{
    if (!m_active)
        return QStringLiteral("inactive");
    if (m_reloadQueued)
        return QStringLiteral("reload");

    // Only the current KWin owner may deliver records.
    const QString sender = message().service();
    if (sender.isEmpty() || sender != m_kwinOwner)
        return QStringLiteral("error:sender");
    if (payload.size() > kMaxPayloadBytes)
        return QStringLiteral("error:size");

    QJsonParseError parseError;
    const QJsonDocument doc = QJsonDocument::fromJson(payload.toUtf8(), &parseError);
    if (parseError.error != QJsonParseError::NoError || !doc.isObject())
        return QStringLiteral("error:json");
    const QJsonObject obj = doc.object();
    if (obj.value(QStringLiteral("v")).toInt(-1) != 1)
        return QStringLiteral("error:version");
    const QString type = obj.value(QStringLiteral("type")).toString();
    // "active"/"output" are protocol-2 record types: the script only sends
    // them when this plugin substituted __PLUGIN_PROTOCOL__ >= 2 into its
    // template, so a rejection here cannot create a sequence gap against a
    // plugin that predates the extension (see kPluginProtocol).
    if (type != QLatin1String("snapshot") && type != QLatin1String("update")
        && type != QLatin1String("remove") && type != QLatin1String("desktop")
        && type != QLatin1String("active") && type != QLatin1String("output")) {
        return QStringLiteral("error:type");
    }

    const int generation = obj.value(QStringLiteral("gen")).toInt(-1);
    if (generation != m_generation) {
        emit desynchronized(QStringLiteral("generation"));
        scheduleReload();
        return QStringLiteral("reload");
    }

    const qint64 seq = qint64(obj.value(QStringLiteral("seq")).toDouble(0));
    if (seq != m_lastSeq + 1) {
        if (seq > 0 && seq <= m_lastSeq)
            return QStringLiteral("ok"); // duplicate delivery, already applied
        emit desynchronized(QStringLiteral("sequence"));
        scheduleReload();
        return QStringLiteral("reload");
    }

    m_lastSeq = seq;
    // The ONLY reload-backoff reset: an accepted, validated record is healthy
    // traffic. A load that merely got accepted by KWin is not (AB-003 K2 —
    // resetting there pinned the backoff at the minimum during persistent
    // post-load desync and re-ran the synchronous D-Bus work every cycle).
    m_reloadBackoffMs = kReloadBackoffMinMs;
    // NOTE: an accepted snapshot envelope does NOT mark the stream as proven
    // and does NOT cancel the arrival deadline (AB-003 remediation R2). The
    // merge layer can still reject the payload (malformed windows array, or a
    // single bad window record — snapshots apply atomically), and a rejected
    // snapshot must leave recovery armed. The consumer confirms application
    // through noteSnapshotApplied().
    m_pending.append(payload);
    if (m_pending.size() > kMaxPendingRecords) {
        emit desynchronized(QStringLiteral("overflow"));
        scheduleReload();
        return QStringLiteral("reload");
    }
    if (!m_flushTimer->isActive())
        m_flushTimer->start();
    return QStringLiteral("ok");
}

void KWinEventBridge::noteSnapshotApplied()
{
    // Consumer-side proof (AB-003 remediation R2): WindowService calls this
    // only after BridgeRecords actually APPLIED a snapshot payload from the
    // batch this object emitted, i.e. sender/generation/sequence were validated
    // and the payload itself was usable. That is the strongest readiness
    // statement available without duplicating the merge layer's validation in
    // C++, and it makes `snapshotSeen` mean the same thing here and in QML.
    //
    // A note arriving while a reload is queued belongs to the dead generation
    // and is ignored; reloadNow() re-arms the deadline for the new one.
    // Not Q_SCRIPTABLE: this is an in-process QML call and is deliberately not
    // reachable from the bus (record() stays the only exported method).
    if (!m_active || m_reloadQueued)
        return;
    m_snapshotTimer->stop();
    if (!m_snapshotSeen) {
        m_snapshotSeen = true;
        emit snapshotSeenChanged();
    }
}

void KWinEventBridge::handleKWinOwnerChanged(const QString &service, const QString &oldOwner,
                                             const QString &newOwner)
{
    Q_UNUSED(service);
    Q_UNUSED(oldOwner);
    // The tracked owner (m_kwinOwner), not the reported oldOwner, defines what
    // this bridge is bound to: a name takeover can be reported with an empty or
    // stale oldOwner while the name was continuously owned.

    if (newOwner.isEmpty()) {
        // KWin went away: the stream and every derived window state are invalid.
        m_kwinOwner.clear();
        setScriptLoaded(false);
        m_scriptRegisteredInKWin = false; // died with that KWin instance
        setConnected(false);
        if (m_active) {
            // resetStreamState() invalidates snapshot readiness and its
            // deadline: nothing from the dead KWin instance may keep the
            // bridge looking authoritative.
            resetStreamState();
            emit desynchronized(QStringLiteral("kwin-owner-lost"));
        }
        return;
    }

    if (newOwner == m_kwinOwner && m_connected) {
        // Watcher noise / duplicate signal for the owner we are already bound
        // to: nothing changed, so no invalidation and no reload.
        return;
    }

    // The owner identity was actually REPLACED while we were bound to a
    // different instance. This path never passes through an empty (owner lost)
    // state, so `connected` stays true and the transport layer alone cannot
    // tell anyone anything is wrong — therefore the invalidation is explicit
    // here rather than delegated to the queued reload:
    //   - stream state + snapshot readiness + the arrival deadline are reset,
    //   - the old instance's script is gone with it (readiness and the cleanup
    //     obligation both clear),
    //   - and consumers are notified on the desync channel so cached window
    //     authority and every event capability proof drop immediately.
    const bool replacement = !m_kwinOwner.isEmpty();
    m_kwinOwner = newOwner;
    setConnected(true);
    if (!m_active)
        return; // not started (or already stopping): nothing to invalidate

    resetStreamState();
    setScriptLoaded(false);
    m_scriptRegisteredInKWin = false; // died with the previous instance
    if (replacement) {
        // Only a real replacement wipes consumer-cached state. The first owner
        // after start() proves nothing that anyone could still believe (the
        // bridge was never connected), and emitting here would needlessly
        // discard fallback-populated window state.
        emit desynchronized(QStringLiteral("kwin-owner-replaced"));
    }
    scheduleReload(); // coalesced: load a fresh script into the new instance
}

void KWinEventBridge::flushPending()
{
    if (m_pending.isEmpty())
        return;
    const QStringList batch = m_pending;
    m_pending.clear();
    emit batchReceived(QStringLiteral("[") + batch.join(QLatin1Char(',')) + QStringLiteral("]"));
}

void KWinEventBridge::reloadNow()
{
    m_reloadQueued = false;
    if (!m_active)
        return;

    // New generation: nothing is loaded or proven any more, and the previous
    // generation's arrival deadline must not fire for this one.
    resetStreamState();
    setScriptLoaded(false);
    // A fresh generation restarts the stream: the new script instance
    // numbers its records from 1 again, so the previous generation's last
    // accepted sequence must not survive (otherwise the new snapshot is
    // silently dropped as a "duplicate" and the shell keeps stale state).
    // Within-generation duplicate delivery protection is unaffected; stale
    // cross-generation replays are still rejected by the generation check.
    m_lastSeq = 0;
    m_generation = int(QRandomGenerator::global()->bounded(1u, 2000000000u));
    if (!ensureScriptFile()) {
        scheduleReload();
        return;
    }
    if (!m_connected)
        return; // deferred: the owner watcher reloads when KWin appears
    if (!loadScriptIntoKWin()) {
        scheduleReload();
        return;
    }
    // K5: the load was accepted, which is NOT the same as the script
    // delivering records — the script's own callDBus() cannot report delivery
    // failures. Arm ONE bounded deadline for this generation; it is cancelled
    // by the first validated snapshot and stopped by any stream reset, so a
    // silent successful load retries instead of sitting trusted-but-empty.
    m_snapshotTimer->start(kSnapshotArrivalMs);
}

void KWinEventBridge::handleSnapshotDeadline()
{
    // Stale callback guard: only the still-current, still-unproven stream of a
    // running bridge may act on its own deadline.
    if (!m_active || m_snapshotSeen)
        return;
    emit desynchronized(QStringLiteral("no-snapshot"));
    // scheduleReload() resets the stream (stopping this timer) and ignores
    // re-entry while a reload is already queued, so deadlines can never
    // overlap or stack retry timers. Backoff is NOT reset here, so repeated
    // silent loads back off exponentially.
    scheduleReload();
}

bool KWinEventBridge::ensureScriptFile()
{
    QFile templateFile(m_templatePath);
    if (!templateFile.open(QIODevice::ReadOnly))
        return false;
    QString content = QString::fromUtf8(templateFile.readAll());
    templateFile.close();
    content.replace(QStringLiteral("__BUS_NAME__"), m_busName)
        .replace(QStringLiteral("__GENERATION__"), QString::number(m_generation))
        .replace(QStringLiteral("__PLUGIN_PROTOCOL__"), QString::number(kPluginProtocol));

    QFile out(m_scriptPath);
    if (!out.open(QIODevice::WriteOnly | QIODevice::Truncate))
        return false;
    out.write(content.toUtf8());
    out.close();
    out.setPermissions(QFileDevice::ReadOwner | QFileDevice::WriteOwner);
    return true;
}

bool KWinEventBridge::loadScriptIntoKWin()
{
    const QDBusConnection bus = QDBusConnection::sessionBus();
    if (!bus.isConnected())
        return false;

    // Three sequential calls: each is individually bounded by kDbusTimeoutMs,
    // and the sequence as a whole is bounded by kLoadBudgetMs so a hung KWin
    // cannot freeze the GUI thread for their combined duration (AB-003 K1).
    QElapsedTimer clock;
    clock.start();
    // ONE evaluation per call: the value checked and the value passed to
    // bus.call() are the same strictly positive number. Reading the elapsed
    // time twice (guard here, ceiling there) could pass a value that had gone
    // non-positive in between, and a negative timeout means "use the default
    // timeout" to Qt — i.e. the unbounded freeze this budget exists to prevent.
    const auto nextCallMs = [&clock]() {
        return qsbridge::boundedCallTimeoutMs(clock.elapsed(), kLoadBudgetMs,
                                             kDbusTimeoutMs);
    };

    // Remove any previous instance under our stable pluginName (orphan cleanup
    // after a shell crash, or our own previous generation before a reload).
    // Best effort: an error reply here is ignored exactly as before.
    const int unloadMs = nextCallMs();
    if (unloadMs <= 0)
        return false; // budget exhausted before this call could be bounded
    const QDBusMessage unloaded =
        boundedKWinCall(bus, QLatin1String(kScriptingPath), QLatin1String(kScriptingIface),
                        QStringLiteral("unloadScript"), {m_pluginName}, unloadMs);
    if (unloaded.type() == QDBusMessage::ReplyMessage)
        m_scriptRegisteredInKWin = false; // nothing of ours is registered now

    const int loadMs = nextCallMs();
    if (loadMs <= 0)
        return false;
    const QDBusMessage loaded =
        boundedKWinCall(bus, QLatin1String(kScriptingPath), QLatin1String(kScriptingIface),
                        QStringLiteral("loadScript"), {m_scriptPath, m_pluginName},
                        loadMs);
    // Error replies (unknown service/interface, invalid path, timeout) and
    // malformed replies both fail here, replacing the old QDBusReply checks.
    if (loaded.type() != QDBusMessage::ReplyMessage || loaded.arguments().isEmpty())
        return false;
    bool idOk = false;
    const int scriptId = loaded.arguments().constFirst().toInt(&idOk);
    if (!idOk || scriptId < 0)
        return false;

    // From this point KWin holds a script under our plugin name, even if the
    // run below fails: record the CLEANUP obligation before the readiness fact
    // (AB-003 remediation R4).
    m_scriptRegisteredInKWin = true;

    const int runMs = nextCallMs();
    if (runMs <= 0)
        return false; // obligation stays recorded; stop() still unloads
    const QString scriptObjectPath =
        QString(QLatin1String(kScriptingPath)) + QStringLiteral("/Script")
        + QString::number(scriptId);
    const QDBusMessage ran = boundedKWinCall(bus, scriptObjectPath,
                                             QLatin1String(kScriptIface),
                                             QStringLiteral("run"), {}, runMs);
    if (ran.type() != QDBusMessage::ReplyMessage)
        return false; // loaded but not running: cleanup obligation persists

    setScriptLoaded(true);
    return true;
}

void KWinEventBridge::scheduleReload()
{
    resetStreamState();
    if (m_reloadQueued)
        return;
    m_reloadQueued = true;
    // Arm with the current delay, then double for the NEXT failure. Because
    // only accepted records reset it, repeated unsuccessful reload cycles walk
    // 200 -> 400 -> 800 ... and settle at kReloadBackoffMaxMs.
    m_reloadTimer->start(m_reloadBackoffMs);
    m_reloadBackoffMs = qMin(m_reloadBackoffMs * 2, kReloadBackoffMaxMs);
}

void KWinEventBridge::resetStreamState()
{
    m_pending.clear();
    m_flushTimer->stop();
    // Snapshot readiness belongs to a stream, not to the bridge: reload,
    // desync, KWin owner change and teardown all invalidate it, along with
    // the arrival deadline armed for that stream.
    m_snapshotTimer->stop();
    if (m_snapshotSeen) {
        m_snapshotSeen = false;
        emit snapshotSeenChanged();
    }
}

void KWinEventBridge::setScriptLoaded(bool loaded)
{
    if (m_scriptLoaded == loaded)
        return;
    m_scriptLoaded = loaded;
    emit scriptLoadedChanged();
}

void KWinEventBridge::setConnected(bool connected)
{
    if (m_connected == connected)
        return;
    m_connected = connected;
    emit connectedChanged();
}
