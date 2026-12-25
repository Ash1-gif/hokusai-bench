"""Amounts of money in cents."""


def read_amount(text):
    """'12,50' or '12.50 €' becomes 1250 cents."""
    text = text.replace("€", "").strip().replace(",", ".")
    euros, _, cents = text.partition(".")
    return int(euros or 0) * 100 + int((cents + "00")[:2])


def show_amount(cents):
    """1250 becomes '12,50 €'."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100},{cents % 100:02d} €"
