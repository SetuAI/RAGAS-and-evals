
# fund_facts.json — What It Contains, Explained Simply

---

## 1. What is this file?

`fund_facts.json` is one file that holds **every fact about all 10 Sahyadri funds** in a form that Python can read.

- The 10 factsheet PDFs show these facts as pages and tables, for people to read.
- `fund_facts.json` holds the **same facts** as plain data, for code to read.

Both are made from the same source (`data/generator/funds_data.py`), so the numbers in the JSON and the numbers in the PDFs are always identical.

> Sahyadri Mutual Fund is made up for training. Every number in this file is invented.

---

## 2. Why do we need it?

The RAG system never reads this file. It only reads the PDFs. We use this file for three other jobs:

| Job                                                | How the file is used                                                                                 |
| -------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| **Write the correct answers for testing**    | Each test question in the golden set gets its correct answer copied from here.                       |
| **Check those answers**                      | Code can confirm that the correct answer in the test set matches the real value.                     |
| **Give the ambiguity checker the fund list** | `config.py` reads the 10 fund names from here, so the LLM knows that "bluechip" matches two funds. |

Here, we can notice: if the RAG system could read this file, it could look answers up directly and our evaluation would test nothing. So the system answers from the PDFs, and we score its answers against this file.

---

## 3. The overall shape

```json
{
  "amc": "Sahyadri Mutual Fund",
  "as_on": "31 October 2026",
  "entry_load": "Not applicable (no entry load is charged on any mutual fund scheme).",
  "plans": "Direct Plan and Regular Plan. Each plan offers Growth Option and IDCW ...",
  "funds": [ ...10 fund objects... ]
}
```

| Key            | What it means                                                                                                                 |
| -------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `amc`        | The fund company's name. AMC stands for Asset Management Company: the company that runs the funds.                            |
| `as_on`      | The date all the numbers belong to. NAV, AUM and returns change every day, so a factsheet always says "as on" a date.         |
| `entry_load` | A fee charged when you **buy** units. It is the same for all 10 funds (there is none), so it is stored once at the top. |
| `plans`      | The plans every fund offers. Also the same for all funds, so stored once.                                                     |
| `funds`      | A list of 10 objects, one per fund. This is where almost everything is.                                                       |

---

## 4. Inside one fund object

Below is every field, using **F05 — Sahyadri Small Cap Fund** as the example. The last column tells you which section of the PDF shows the same information.

### 4.1 Who and what the fund is

| Field         | Example value                                                                 | What it means                                                                                                          | PDF section |
| ------------- | ----------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- | ----------- |
| `id`        | `"F05"`                                                                     | A short, fixed code for the fund. Used in chunk IDs (`F05_load_structure`) and test labels (`F05:load_structure`). | —          |
| `name`      | `"Sahyadri Small Cap Fund"`                                                 | The full name of the fund.                                                                                             | Header      |
| `category`  | `"Small Cap Fund"`                                                          | The type of fund. Small cap means it mostly buys shares of smaller companies.                                          | Header      |
| `type`      | `"An open-ended equity scheme predominantly investing in small cap stocks"` | The official one-line description. "Open-ended" means you can buy or sell units on any working day.                    | Header      |
| `file_name` | `"F05_sahyadri_small_cap_fund.pdf"`                                         | Which PDF this fund's facts are printed in.                                                                            | —          |

### 4.2 Basic details

| Field             | Example value                                                                      | What it means                                                                                                                                                              | PDF section             |
| ----------------- | ---------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------- |
| `launch_date`   | `"14 February 2017"`                                                             | The day the fund started.                                                                                                                                                  | 1. Fund at a Glance     |
| `fund_managers` | `[{"name": "Neha Bhosale", "since": "February 2017", "experience": "14 years"}]` | The person (or people) who decide what the fund buys. It is a list because some funds have two managers (the Balanced Advantage Fund has one for equity and one for debt). | 1                       |
| `benchmark`     | `"Nifty Smallcap 250 TRI"`                                                       | The market index the fund compares itself with. If the fund's return is higher than the benchmark's, the fund did better than the market.                                  | 1                       |
| `aum_cr`        | `"6,742.90"`                                                                     | Assets Under Management, in crore rupees: the total money invested in the fund. 1 crore = 1,00,00,000 rupees.                                                              | 1                       |
| `riskometer`    | `"Very High"`                                                                    | The official risk level, from Low to Very High. Liquid funds are low; small cap funds are very high.                                                                       | 1                       |
| `objective`     | `"To generate long-term capital appreciation by investing ..."`                  | What the fund is trying to achieve.                                                                                                                                        | 2. Investment Objective |

### 4.3 Price and cost

| Field             | Example value                                                 | What it means                                                                                                                       | PDF section              |
| ----------------- | ------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- | ------------------------ |
| `nav`           | `{"Direct - Growth": "58.31", "Regular - Growth": "51.76"}` | Net Asset Value: the price of one unit of the fund, in rupees, on the `as_on` date.                                               | 3. NAV and Expense Ratio |
| `expense_ratio` | `{"Direct": "0.79%", "Regular": "1.92%"}`                   | The yearly fee the fund takes from your investment. The Direct Plan is cheaper because no distributor (agent) is paid a commission. | 3                        |

Here, we can notice: NAV and expense ratio have **two values each**, one per plan. That is why "What is the expense ratio of Small Cap?" is ambiguous unless the plan is named.

### 4.4 Rules for buying and selling

| Field           | Example value                                                                                                      | What it means                                                                                                                                 | PDF section       |
| --------------- | ------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------- | ----------------- |
| `exit_load`   | `"2% if redeemed or switched out within 18 months from the date of allotment. Nil if redeemed after 18 months."` | A fee charged when you **sell** units too early. Here: sell within 18 months and you lose 2%; sell after 18 months and you pay nothing. | 4. Load Structure |
| `min_sip`     | `"Rs 1,000 per month (minimum 6 instalments)"`                                                                   | The smallest monthly amount for a SIP (Systematic Investment Plan: investing a fixed amount every month).                                     | 4                 |
| `min_lumpsum` | `"Rs 5,000 and in multiples of Re 1 thereafter"`                                                                 | The smallest one-time investment.                                                                                                             | 4                 |

### 4.5 Performance

```json
"returns": {
  "columns":   ["1 Year", "3 Years", "5 Years", "Since Inception"],
  "fund":      ["19.4%",  "27.6%",   "31.2%",   "22.7%"],
  "benchmark": ["17.9%",  "26.2%",   "29.4%",   "18.9%"]
}
```

| Part          | What it means                                                        |
| ------------- | -------------------------------------------------------------------- |
| `columns`   | The time periods. "Since Inception" means since the launch date.     |
| `fund`      | The fund's return for each period, in the same order as `columns`. |
| `benchmark` | The benchmark's return for the same periods.                         |

Read it column by column: over **1 Year** the fund returned **19.4%** and the benchmark returned **17.9%**, so the fund did better by 1.5 percentage points.

The Liquid Fund uses different columns (`7 Days`, `15 Days`, `1 Month`, `1 Year`, `3 Years`, `5 Years`), because people hold liquid funds for days, not years.

### 4.6 What the fund owns

| Field              | Example value                                                                                             | What it means                                                                                                                                                          | PDF section           |
| ------------------ | --------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------- |
| `holdings_title` | `"Top 10 Equity Holdings"`                                                                              | The heading printed above the holdings table.                                                                                                                          | 6                     |
| `holdings`       | `[["Kaynes Technology India Ltd.", "3.1%"], ["Blue Star Ltd.", "2.9%"], ...]`                           | The 10 biggest investments, each as `[name, % of the fund]`, biggest first. For debt funds these are bonds and treasury bills, with their credit rating in brackets. | 6. Holdings           |
| `breakup_title`  | `"Sector Allocation (% of net assets)"`                                                                 | The heading of the next table. It changes by fund type (see below).                                                                                                    | 7                     |
| `breakup`        | `[["Capital Goods & Construction", "18.4%"], ["Financial Services", "16.2%"], ...]`                     | How the money is spread across groups. The percentages add up to 100%.                                                                                                 | 7. Allocation breakup |
| `breakup2_title` | `"Market Capitalisation Split"`                                                                         | The heading of the second breakup table.                                                                                                                               | 8                     |
| `breakup2`       | `[["Large Cap", "0.0%"], ["Mid Cap", "12.3%"], ["Small Cap", "83.2%"], ["Cash & Equivalents", "4.5%"]]` | A second view of the portfolio.                                                                                                                                        | 8. Portfolio details  |

What `breakup` and `breakup2` hold depends on the fund type:

| Fund type                    | `breakup` shows                       | `breakup2` shows                                                       |
| ---------------------------- | --------------------------------------- | ------------------------------------------------------------------------ |
| Equity funds (F01, F03–F06) | Sector allocation                       | Market-cap split (large / mid / small)                                   |
| Index fund (F02)             | Sector allocation                       | Tracking error and tracking difference (how closely it follows Nifty 50) |
| Balanced Advantage (F07)     | Equity vs debt vs cash                  | Debt yield and duration                                                  |
| Debt funds (F08–F10)        | Credit quality (Sovereign, AAA, A1+ …) | Yield to maturity, average maturity, duration                            |

### 4.7 Risk numbers

| Field      | Example value                                                                                       | What it means                                                                                                                                                                                                                                                                                                                                                | PDF section    |
| ---------- | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------- |
| `ratios` | `[["Standard Deviation (annualised)", "18.7%"], ["Beta", "0.86"], ["Sharpe Ratio", "1.14"], ...]` | Each item is `[measure, value]`. **Standard deviation**: how much the returns move up and down (higher = bumpier). **Beta**: how much the fund moves when the market moves (1.0 = same as the market). **Sharpe ratio**: return earned per unit of risk (higher = better). Debt funds show their **Potential Risk Class** instead. | 9. Risk ratios |

### 4.8 Rules and notes

| Field                | Example value                                                                                 | What it means                                                                                                                                      | PDF section          |
| -------------------- | --------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------- |
| `asset_allocation` | `[["Equity of small cap companies", "65%", "100%"], ...]`                                   | Each item is `[what, minimum %, maximum %]`: the limits the fund promises to stay within. Here, at least 65% must always be in small cap shares. | 10. Asset allocation |
| `extra_notes`      | `["Fresh lump sum investments above Rs 2 lakh per PAN per day are temporarily paused ..."]` | Special facts that apply to only this fund. Often empty (`[]`). These are good test questions because they exist in only one place.              | 11. Important notes  |
| `tax_note`         | `"Equity-oriented scheme. Capital gains are taxed as per equity taxation rules ..."`        | How gains from this fund are taxed, in general terms.                                                                                              | 11                   |

---

## 5. The traps built into the data

These facts are in the file **on purpose**, to test the ambiguity checker and the reranker:

| Trap                              | Where to see it in the JSON                                                             | What it tests                                                               |
| --------------------------------- | --------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| Two "Bluechip" funds              | F01 `name` = "Sahyadri Bluechip Fund", F02 `name` = "Sahyadri Bluechip Index Fund"  | Does the ambiguity checker notice that "the bluechip fund" means two funds? |
| Every fund has two plans          | `nav` and `expense_ratio` each have Direct and Regular                              | Does it notice that the plan is missing?                                    |
| Look-alike exit loads             | F04 `exit_load` = 1% within 1 year; F05 `exit_load` = 2% within 18 months           | Does the reranker put the right fund's chunk first?                         |
| Same manager on two funds         | Neha Bhosale on F04 and F05; Priya Nair on F09 and F10; Anjali Deshpande on F01 and F06 | Does the answer list every fund the person manages?                         |
| Same benchmark                    | F03 and F06 both use "Nifty 500 TRI"                                                    | Does the system mix up two funds with the same benchmark?                   |
| Fund did worse than its benchmark | F04 `returns`: 1 Year fund 21.8% vs benchmark 23.4%                                   | Does the answer report this honestly?                                       |
| Two managers                      | F07 `fund_managers` has 2 entries                                                     | Does the answer give both names?                                            |
| Day-by-day exit load              | F08 `exit_load`: Day 1 0.0070% … Day 7 onwards Nil                                   | Does the answer copy the exact numbers?                                     |
| Rule found in one place only      | F05 `extra_notes` (lump-sum pause), F06 `extra_notes` (lock-in per SIP instalment)  | Does retrieval find a fact that appears in just one chunk?                  |

---

## 6. From this file to a test question

How one value becomes a question in the golden test set:

```
fund_facts.json
  → funds[4]                      (F05, Sahyadri Small Cap Fund)
  → "exit_load"                   ("2% if redeemed ... within 18 months ... Nil if redeemed after 18 months.")
  → shown in PDF section 4        (Load Structure)
  → chunk label "F05:load_structure"
```

Golden set entry:

```json
{
  "question": "What is the exit load of Sahyadri Small Cap Fund?",
  "reference": "2% if redeemed or switched out within 18 months from the date of allotment. Nil if redeemed after 18 months.",
  "relevant": ["F05:load_structure"]
}
```

- `reference` is copied from the JSON → used by RAGAS Context Recall and our completeness judge.
- `relevant` points to the PDF section → used by Precision@K and Recall@K.

---

## 7. If you want to change a number

Do **not** edit `fund_facts.json` by hand. If you do, the JSON and the PDFs will disagree, and the tests will mark correct answers as wrong.

Instead:

1. Change the number in `data/generator/funds_data.py`.
2. Run `python3 data/generator/generate_factsheets.py --out data/factsheets`. This rebuilds the 10 PDFs **and** `fund_facts.json`.
3. Move the new `fund_facts.json` from `data/factsheets/` to `data/`.
4. Run `python3 -m src.ingestion.ingest` again so Chroma holds the new text.
