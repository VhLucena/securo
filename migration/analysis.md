# Securo migration analysis

## Source structure

The seven workbooks contain a transaction ledger in the `Dados` sheet:

```text
Mes | Data | Descrição | Categoria | Valor
```

They do not contain an account column, account IDs, balances, currencies, or
bank statement identifiers. The `Principal` sheets are monthly budget
summaries, not additional transaction sources. Other sheets such as `Previsoes`
and `Saldo Diario` are not imported as transactions.

## Overlap and deduplication

`Orcamento_21.xlsx` and `Orcamento_22.xlsx` overlap almost completely. The
same transaction rows appear in both files, usually with the same date,
description, amount, and category. Exact duplicates are therefore treated as
overlapping workbook history, not transfers.

The converter keeps one copy and writes removed copies to
`prepared/duplicate_candidates.csv`.

## Current conversion result

- 4,898 deduplicated transactions
- 2020-01-06 through 2026-02-28
- BRL amounts, preserving positive income and negative outflow signs
- 1,103 duplicate rows excluded from the import set
- 148 rows had only a month, so they use the first day of that month and are
  marked `date_precision=month` in the audit file
- 4 zero-value rows excluded
- 2 rows have no usable amount and remain in `conversion_errors.csv`
- Net movement in the deduplicated ledger: R$ 221,473.31

## Account decision

The recommended first account is:

```text
Historical consolidated account
Type: checking
Currency: BRL
Import: prepared/accounts/historical_consolidated.csv
```

This is deliberately one account. Splitting rows into XP, Mercado Pago,
VA/VR, Wise, or Nubank based on merchant text would be unsafe because:

- the source has no account field;
- transfer counterpart rows are usually absent;
- `Mercado Pago` merchant purchases and `Fatura Mercado Pago` payments are
  mixed;
- VA/VR inflows and spending are recorded in the same consolidated ledger;
- XP contributions, investment income, and investment purchases are not a
  complete investment-account statement;
- Wise appears mainly as an outgoing destination without destination balances
  or currency information.

Those accounts are listed as future hypotheses in `prepared/account_plan.csv`.
They should only be created and populated after obtaining account-level
statements or confirming the source account for each period.

## Category decision

The current workspace was initialized with Securo's English system categories.
The converter therefore maps clear source categories to those existing names:

- `Comer Fora` -> `Food & Dining`
- `Assinaturas de Serviços` -> `Subscriptions`
- `Compras pessoais` and `Compras casa` -> `Shopping`
- `Saúde e bem estar` and `Terapia` -> `Health`
- `Lazer e Hobbies` -> `Leisure`
- `Casa` and `Moradia` -> `Housing`
- `Taxas e Impostos` and `Impostos e Taxas` -> `Taxes & Fees`
- `Salário Fixo`, `Salário Variável`, and `Outras Receitas` -> `Salary & Income`
- `Aportes` -> `Investments`
- `Repasses` -> `Transfers`

Categories with no safe default equivalent are preserved as custom categories.
The complete setup list is `prepared/category_plan.csv`. Custom categories
must exist in the blank Securo workspace before import for the importer to
assign them automatically.

## Review before import

`prepared/review_transactions.csv` contains only rows needing judgment:

- month-only dates;
- possible transfers or investment movements;
- investment income/holding rows;
- card-bill or balance-adjustment rows;
- benefit activity;
- rows whose descriptions mention a possible institution/account.

The main import CSV is still intentionally complete. Review rows are not
removed automatically because removing them would change historical totals.

## Import sequence

1. Create the recommended BRL checking account.
2. Ensure the Securo Portuguese default categories exist.
3. Create the custom categories listed in `category_plan.csv`.
4. Import `accounts/historical_consolidated.csv` with duplicate detection on.
5. In the import preview, verify category matches and review failed rows.
6. Set the account opening balance separately if the historical ledger should
   reconcile to a known bank balance.
7. Only after obtaining account statements, create separate accounts and model
   transfer pairs for XP, Mercado Pago, VA/VR, Wise, or Nubank.
