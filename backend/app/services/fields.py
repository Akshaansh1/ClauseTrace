"""The five fields: what to search for and what to ask the LLM."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    name: str
    keywords: str  # used by the BM25 search
    question: str  # used in the prompt


PARTIES = Field(
    name="parties",
    keywords="agreement made entered into by and between among parties party "
    "corporation company inc llc ltd hereinafter referred",
    question="Who are the parties that sign this contract? Give `value` as a list of their full "
    'legal names, without addresses, descriptions or defined terms such as (the "Company"). '
    "The quote must contain every name in the list, spelled the same way.",
)
AGREEMENT_DATE = Field(
    name="agreement_date",
    keywords="agreement dated date made entered into as of day of executed signed "
    "january february march april may june july august september october november december",
    question="On what date was this contract made, dated or signed? If the opening gives no such "
    "date, use the date written beside the signatures. A date that is given only as the date the "
    "contract takes effect does not count. Give `value` as YYYY-MM-DD.",
)
EFFECTIVE_DATE = Field(
    name="effective_date",
    keywords="effective date commence commencing commencement",
    question="On what date does this contract take effect? Give `value` as YYYY-MM-DD.",
)
GOVERNING_LAW = Field(
    name="governing_law",
    keywords="governed by construed in accordance with the laws of the state of governing law "
    "jurisdiction applicable law",
    question="Which state's or country's law governs this contract? Give `value` as the name "
    "only, spelled as in the quote, for example `New York`.",
)
LIABILITY_CAP = Field(
    name="liability_cap",
    keywords="limitation of liability aggregate total cumulative liability shall not exceed "
    "in no event liable amount paid damages maximum limited to",
    question="Which clause limits the amount of money a party can be liable for? A clause that "
    "only excludes types of damages, such as indirect damages, is not a cap. Give `value` as "
    "the full sentence that sets the cap, copied exactly. `quote` is the same sentence.",
)

FIELDS = (PARTIES, AGREEMENT_DATE, EFFECTIVE_DATE, GOVERNING_LAW, LIABILITY_CAP)
DATE_FIELDS = (AGREEMENT_DATE.name, EFFECTIVE_DATE.name)
