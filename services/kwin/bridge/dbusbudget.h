#pragma once

/*
 * Dependency-free arithmetic for the bounded synchronous KWin calls
 * (AB-003 remediation R3).
 *
 * Kept Qt-free on purpose: the plugin can use it, and a regression test can
 * compile and EXECUTE the exact shipped function without Qt, D-Bus or the
 * plugin binary.
 */
namespace qsbridge {

/*
 * Timeout in milliseconds to pass to ONE blocking D-Bus call, given how much
 * of the whole-sequence budget has already been spent.
 *
 * Returns a strictly positive value capped by perCallMs, or 0 when the budget
 * is exhausted — the caller must then abort instead of issuing the call.
 *
 * A non-positive value must never reach QDBusConnection::call(): Qt treats a
 * negative timeout as "use the default timeout" (25 s), which would silently
 * reintroduce the unbounded GUI-thread freeze this arithmetic exists to
 * prevent. The caller therefore checks the SAME value it passes.
 */
inline int boundedCallTimeoutMs(long long elapsedMs, int budgetMs, int perCallMs)
{
    if (budgetMs <= 0 || perCallMs <= 0)
        return 0;
    const long long left = static_cast<long long>(budgetMs) - elapsedMs;
    if (left <= 0)
        return 0;
    // capped <= perCallMs <= INT_MAX, so the narrowing cast cannot overflow.
    const long long capped = (left < perCallMs) ? left : perCallMs;
    return static_cast<int>(capped);
}

} // namespace qsbridge
