"""Who owes whom?"""


def balances(expenses, people):
    """Positive: gets money back. Negative: owes money."""
    result = dict.fromkeys(people, 0)
    for e in expenses:
        part = e["cents"] // len(e["for"])
        rest = e["cents"] - part * len(e["for"])
        result[e["who"]] += e["cents"]
        for i, person in enumerate(e["for"]):
            result[person] -= part + (1 if i < rest else 0)
    return result


def payments(balance):
    """Few payments that settle everything: the largest debt pays the largest credit first."""
    left = dict(balance)
    out = []
    while True:
        debtor = min(left, key=left.get)
        creditor = max(left, key=left.get)
        cents = min(-left[debtor], left[creditor])
        if cents <= 0:
            return out
        left[debtor] += cents
        left[creditor] -= cents
        out.append((debtor, creditor, cents))
