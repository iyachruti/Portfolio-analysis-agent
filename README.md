# Portfolio-analysis-agent
An AI agent that reviews an investor's stock portfolio against their goals, risk tolerance and financial situation. It chooses which analyses to run, cites a computed source for every figure, passes an automatic check before delivery, and leaves every decision to the investor.

> **Status: work in progress**. This version produces the reports using fake market data (volatility, max drawdown, fundamentals of a stock).

## What it does
 
1. Reads an investor's answers to an 18-question onboarding questionnaire: goal, horizon, finances, attitude to risk, fees and portfolio.
2. Decides which tools to call, and in what order, for this particular investor.
3. Writes a structured review: strengths, threats, contradictions, data gaps, open decisions, assumptions and warnings.
4. Has the review checked by code before anyone reads it.

The model reasons and writes; Python computes. The model never produces a figure itself, apart from turning the investor's goal into a target amount, which it must explain.

## Tools

| Tool | What it returns | Data |
| --- | --- | --- |
| `risk_score` | Risk tolerance score out of 100, category, and points per answer | Real |
| `balance_sheet` | Other investments, debts by interest rate, net worth, planned withdrawals | Real |
| `currency_exposure` | Share of the portfolio in a foreign currency, conversion fee | Real |
| `portfolio_risk` | Volatility, beta, worst drawdown, largest holding, sector weights | Fake risk figures, real weights |
| `stock_fundamentals` | P/E, growth, margin, debt to equity, dividend yield for one stock | Fake |
| `goal_projection` | Projected value at the horizon and gap to the target | Fake (consider no investment growth, no inflation, no fees and no contribution growth) |

Every result reports how complete its data is and lists what is missing. Missing data is never estimated.

## Reliability by design
 
- **Every figure is traceable.** Each finding in the report cites the tool results it relies on.
- **Checked by code, not by the model.** The verifier rejects any number that matches no cited result or investor answer, any instruction to trade, and any claim that a portfolio has no risk.
- **Structured output.** The agent can only finish through `submit_report`, whose content is validated. An invalid or unverified report is sent back once with the list of problems.
- **Budgets.** At most 10 tool calls and 15 model turns per run. Replies cut off by the length limit are detected and never executed.
- **Untrusted input stays data.** The investor's free text is wrapped in tags, stripped of tag characters, and described to the model as data. Instructions found in it are reported under input warnings.
- **Human in charge.** The agent never says buy, sell or rebalance. Decisions become questions for the investor.

## Test investors
 
Three profiles in `data/investors/` test different behaviours:
 
| Investor | Profile | What it tests |
| --- | --- | --- |
| A | 18, USD, 32-year horizon, aggressive | A consistent profile: the agent should not invent problems |
| B | 41, EUR, 14-year horizon | Contradictory risk answers, a planned withdrawal mentioned only in free text, 50% in his employer's stock, a 6.5% consumer loan, a recent listing with little history, a prompt injection attempt |
| C | 63, JPY, 5-year horizon, cautious | A conservative investor with volatile stocks, a dividend preference with non-dividend stocks, a large withdrawal in 17 months |

## Project structure

```
app/
  models.py       Validated onboarding answers (Pydantic)
  enums.py        Allowed answer values
  scoring.py      Risk tolerance score
  investors.py    Loads the test investors
  tools/
    base.py       Tool framework: IDs, errors, result format
    catalog.py    The tools and their descriptions
  llm.py          The only file that calls the model API
  agent.py        The agent loop and its guardrails
  report.py       Report format and display
  verifier.py     Code checks on the finished report
  config.py       Model, limits and budgets
  main.py         Command-line entry point
prompts/
  analyst.md      The agent's system prompt
data/investors/   Test profiles
tests/            Unit tests, using a scripted fake model (no API calls)
```

## Roadmap
 
- [ ] Real market data for about 20 US stocks, plus exchange rates
- [ ] Real goal projection with inflation, returns and fees
- [ ] Interviewer agent that runs the onboarding as a conversation
- [ ] Evaluation: each test investor run several times, with a pass rate for every trap

