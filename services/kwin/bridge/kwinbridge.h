#pragma once

#include <QDBusContext>
#include <QDBusServiceWatcher>
#include <QObject>
#include <QtQml/qqml.h>

class QTimer;

/*
 * KWinEventBridge — in-process QtDBus QML element for Quickshell.
 *
 * Receives authoritative window-state records from a resident KWin script
 * (generated from services/kwin/scripts/kwin-event-bridge.js) that calls the
 * exported `record` D-Bus method on this object's unique session-bus name.
 *
 * Security/lifecycle contract (see docs/development/P0_9_EVENT_BRIDGE_DESIGN.md):
 *  - only the current unique owner of org.kde.KWin may deliver records
 *    (checked through QDBusContext against a QDBusServiceWatcher-tracked owner)
 *  - payloads are bounded; envelope (version/generation/sequence) is validated;
 *    a generation or sequence mismatch emits `desynchronized` and reloads the
 *    owned KWin script for a fresh snapshot
 *  - accepted records are coalesced with a 0 ms single-shot flush timer and
 *    emitted as `batchReceived` (JSON array of payload strings)
 *  - readiness is layered and never inferred from a lower layer (AB-003 K3):
 *      active        bus endpoint registered (transport initialized)
 *      connected     org.kde.KWin currently has an owner
 *      scriptLoaded  loadScript+run accepted for the CURRENT generation
 *      snapshotSeen  the consumer APPLIED a snapshot payload that this object
 *                    accepted for the current generation: envelope validated
 *                    here, payload validated by the shell's merge layer, and
 *                    application confirmed through noteSnapshotApplied().
 *                    Drives the reload state machine together with the layers
 *                    above. Neither a silent load nor a snapshot the merge
 *                    layer rejected is readiness.
 *    Consumers compose these (WindowService gates on arrival it observes
 *    itself); the plugin deliberately exposes no combined "ready" flag so the
 *    composition stays in one place and cannot drift.
 *  - cleanup ownership is separate from readiness: `m_scriptRegisteredInKWin`
 *    records that KWin may hold a script under our stable plugin name (set as
 *    soon as loadScript is accepted, so a load that then fails at run() is
 *    still unloaded). We only ever unload our own plugin name.
 *  - a direct org.kde.KWin owner REPLACEMENT (nonempty -> nonempty, no
 *    intermediate empty state) invalidates the stream and emits
 *    `desynchronized("kwin-owner-replaced")`, because `connected` never changes
 *    and the transport layers cannot report it.
 *  - the script is loaded/run/unloaded only through the public
 *    org.kde.KWin /Scripting D-Bus interface; the per-instance pluginName is a
 *    stable hash of the script template path so orphans from a crashed shell
 *    are positively identified and removed on the next start
 *  - KWin owner loss invalidates the stream (desynchronized) and owner return
 *    reloads the script; nothing is exported except the `record` method
 */
class KWinEventBridge : public QObject, protected QDBusContext
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.quickshell.kwinbridge")
    QML_NAMED_ELEMENT(KWinEventBridge)
    Q_PROPERTY(bool active READ active NOTIFY activeChanged)
    Q_PROPERTY(bool connected READ connected NOTIFY connectedChanged)
    Q_PROPERTY(QString busName READ busName NOTIFY busNameChanged)
    // Layered readiness, see the contract above. Read-only diagnostics for
    // QML; both flags are invalidated on reload, desync, owner change and stop.
    Q_PROPERTY(bool scriptLoaded READ scriptLoaded NOTIFY scriptLoadedChanged)
    Q_PROPERTY(bool snapshotSeen READ snapshotSeen NOTIFY snapshotSeenChanged)

public:
    explicit KWinEventBridge(QObject *parent = nullptr);
    ~KWinEventBridge() override;

    bool active() const { return m_active; }
    bool connected() const { return m_connected; }
    QString busName() const { return m_busName; }
    bool scriptLoaded() const { return m_scriptLoaded; }
    bool snapshotSeen() const { return m_snapshotSeen; }

    // Reads the template, registers the bus endpoint and loads the script.
    // Returns false only for local, non-recoverable failures (unreadable
    // template, unwritable runtime dir, bus registration failure).
    Q_INVOKABLE bool start(const QString &scriptTemplatePath);
    // Unloads the owned script and unregisters the endpoint.
    Q_INVOKABLE void stop();
    // Consumer confirmation that a snapshot payload from the current stream was
    // actually applied by the shell's merge layer. This — not the D-Bus envelope
    // — cancels the snapshot arrival deadline and proves `snapshotSeen`, so a
    // rejected snapshot cannot stall recovery or establish authority. In-process
    // QML call only: Q_INVOKABLE (not a slot, not Q_SCRIPTABLE), so record()
    // stays the only bus-reachable method.
    Q_INVOKABLE void noteSnapshotApplied();

signals:
    void activeChanged();
    void connectedChanged();
    void busNameChanged();
    void scriptLoadedChanged();
    void snapshotSeenChanged();
    // JSON array of validated KWin script payload strings, in order.
    void batchReceived(const QString &jsonArray);
    // The event stream is no longer trustworthy (KWin restart, generation or
    // sequence mismatch, overflow). Consumers must discard cached window
    // state until the next snapshot arrives. The bridge reloads its script.
    void desynchronized(const QString &reason);

public Q_SLOTS:
    // Exported D-Bus method (scriptable slot): the only bus-reachable method.
    Q_SCRIPTABLE QString record(const QString &payload);

private Q_SLOTS:
    void handleKWinOwnerChanged(const QString &service, const QString &oldOwner, const QString &newOwner);
    void flushPending();
    void reloadNow();
    // K5: a load that was accepted but delivered no valid current-generation
    // snapshot must not leave the bridge trusted-but-empty forever.
    void handleSnapshotDeadline();

private:
    bool ensureScriptFile();
    bool loadScriptIntoKWin();
    void scheduleReload();
    void resetStreamState();
    void setConnected(bool connected);
    void setScriptLoaded(bool loaded);

    QString m_busName;
    QString m_pluginName;
    QString m_scriptPath;
    QString m_templatePath;
    QString m_kwinOwner;
    QTimer *m_flushTimer = nullptr;
    QTimer *m_reloadTimer = nullptr;
    QTimer *m_snapshotTimer = nullptr;
    QDBusServiceWatcher *m_ownerWatcher = nullptr;
    QStringList m_pending;
    qint64 m_lastSeq = 0;
    bool m_snapshotSeen = false;
    int m_generation = 0;
    int m_reloadBackoffMs = 200;
    // Cleanup ownership, deliberately separate from readiness: KWin may hold a
    // script registered under m_pluginName even when the load never completed
    // (loadScript accepted, run failed or timed out). Cleared only when an
    // unload succeeded or when the KWin instance holding it is gone.
    bool m_scriptRegisteredInKWin = false;
    bool m_active = false;
    bool m_connected = false;
    bool m_scriptLoaded = false;
    bool m_reloadQueued = false;
};
