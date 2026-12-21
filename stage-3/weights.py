"""Weight of an open exposure on a day (spec section 11). Single definition."""


def weight(criticality, severity, exploited_day, fix_by, day):
    w = criticality * severity
    if exploited_day is not None and exploited_day <= day:
        w *= 10
    if day > fix_by:
        w *= 5
    return w
