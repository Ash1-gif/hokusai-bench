"""WG-Kasse: reads ausgaben.csv, writes abrechnung.txt."""
import csv

from money import read_amount, show_amount
from share import balances, payments

PEOPLE = ["Ada", "Ben", "Cem"]


def load(path):
    """One dict per line of the file."""
    out = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            who_for = row["fuer"].split("+") if row["fuer"] != "alle" else PEOPLE
            out.append({"who": row["wer"], "what": row["was"], "cents": read_amount(row["betrag"]), "for": who_for})
    return out


def bill(expenses):
    """The text the flat share gets to see."""
    lines = ["ABRECHNUNG", ""]
    for e in expenses:
        lines.append(f"{e['who']:4} {e['what']:14} {show_amount(e['cents']):>10}  für {', '.join(e['for'])}")
    lines += ["", f"Zusammen: {show_amount(sum(e['cents'] for e in expenses))}", ""]
    for debtor, creditor, cents in payments(balances(expenses, PEOPLE)):
        lines.append(f"{debtor} zahlt {show_amount(cents)} an {creditor}")
    return "\n".join(lines) + "\n"


def main():
    text = bill(load("ausgaben.csv"))
    with open("abrechnung.txt", "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
