# World Bank Global Indicators - Power BI Python Script
# Run this script using Power BI Desktop > Get Data > Python script.
#
# Required Python packages:
#   pandas
#   requests
#
# The script creates 7 pandas DataFrames:
#   economic, labour_market, trade, poverty,
#   environment, health, technology

import time
import requests
import pandas as pd

# ------------------------------------------------------------
# 1. Settings
# ------------------------------------------------------------

BASE_URL = "https://api.worldbank.org/v2"
START_YEAR = 2016  # Keep years greater than 2015, as in the notebook
PER_PAGE = 1000
REQUEST_TIMEOUT = 60

session = requests.Session()
session.headers.update({
    "User-Agent": "PowerBI-WorldBank-Indicators/1.0"
})


def get_json(url, params=None):
    """Fetch JSON from the World Bank API with basic retry handling."""
    last_error = None

    for attempt in range(3):
        try:
            response = session.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT
            )
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2 ** attempt)

    raise RuntimeError(
        "World Bank API request failed after 3 attempts: {}".format(last_error)
    )


# ------------------------------------------------------------
# 2. Fetch country information
# ------------------------------------------------------------

country_url = BASE_URL + "/country"
country_response = get_json(
    country_url,
    params={"format": "json", "per_page": 400}
)

if not isinstance(country_response, list) or len(country_response) < 2:
    raise RuntimeError("The World Bank API did not return country records.")

countries = pd.DataFrame(country_response[1])

# Extract readable values from nested API fields.
for column in ["region", "incomeLevel", "lendingType"]:
    if column in countries.columns:
        countries[column] = countries[column].apply(
            lambda item: item.get("value")
            if isinstance(item, dict)
            else item
        )

# Use the same country key as the notebook.
countries = countries.rename(columns={"iso2Code": "country_id"})

# Remove columns that the notebook removed.
countries = countries.drop(
    columns=["adminregion", "capitalCity"],
    errors="ignore"
)


# ------------------------------------------------------------
# 3. Indicator groups from the notebook
# ------------------------------------------------------------

indicator_groups = {
    "economic_activity_growth": [
        "NY.GDP.MKTP.KD.ZG",  # GDP growth (annual %)
        "NY.GDP.PCAP.CD"      # GDP per capita (current US$)
    ],

    "labour_market_indicators": [
        "SL.UEM.TOTL.ZS",     # Unemployment, total (% of labour force)
        "SL.UEM.1524.ZS",     # Youth unemployment (% ages 15-24)
        "SL.TLF.TOTL.IN"      # Labour force, total
    ],

    "trade_globalization": [
        "NE.EXP.GNFS.CD",     # Exports of goods and services
        "NE.IMP.GNFS.CD"      # Imports of goods and services
    ],

    "poverty_inequality": [
        "SI.POV.NAHC",        # Poverty headcount ratio at national poverty lines
        "SI.POV.GINI"         # Gini index
    ],

    "environmental_indicators": [
        "EG.FEC.RNEW.ZS",     # Renewable energy consumption (% of total)
        "AG.LND.FRST.ZS"      # Forest area (% of land area)
    ],

    "health_indicators": [
        "SP.DYN.LE00.IN",     # Life expectancy at birth
        "SP.DYN.IMRT.IN",     # Infant mortality rate
        "SH.H2O.BASW.ZS",     # Access to at least basic water services
        "SH.XPD.CHEX.GD.ZS",  # Current health expenditure (% of GDP)
        "SH.IMM.IDPT",        # DPT immunization
        "SH.IMM.MEAS",        # Measles immunization
        "SH.MMR.RISK.ZS",     # Risk of maternal death
        "SH.DTH.COMM.ZS",     # Deaths from communicable diseases
        "SH.TBS.INCD",        # Tuberculosis incidence
        "SH.STA.BRTC.ZS",     # Births attended by skilled health staff
        "SH.STA.MMRT",        # Maternal mortality ratio
        "SP.POP.65UP.TO.ZS",  # Population ages 65 and above
        "SH.HIV.INCD.ZS"      # HIV incidence rate
    ],

    "technology_indicators": [
        "IT.NET.USER.ZS",     # Individuals using the Internet
        "IT.CEL.SETS.P2"      # Mobile cellular subscriptions
    ]
}


# ------------------------------------------------------------
# 4. Fetch observations for every indicator
# ------------------------------------------------------------

def fetch_indicator(indicator_code):
    """Fetch all pages for one indicator and return its observations."""
    url = BASE_URL + "/country/all/indicator/" + indicator_code
    params = {
        "format": "json",
        "per_page": PER_PAGE,
        "page": 1
    }

    first_response = get_json(url, params=params)

    if not isinstance(first_response, list) or len(first_response) < 2:
        return pd.DataFrame()

    metadata = first_response[0] or {}
    total_pages = int(metadata.get("pages", 1) or 1)
    records = []

    for page_number in range(1, total_pages + 1):
        if page_number == 1:
            page_response = first_response
        else:
            params["page"] = page_number
            page_response = get_json(url, params=params)

        if not isinstance(page_response, list) or len(page_response) < 2:
            continue

        page_records = page_response[1] or []
        if page_records:
            records.extend(page_records)

        # Small pause between requests.
        if page_number < total_pages:
            time.sleep(0.2)

    if not records:
        return pd.DataFrame()

    df = pd.json_normalize(records)

    required_columns = [
        "country.id",
        "country.value",
        "indicator.id",
        "indicator.value",
        "date",
        "value"
    ]

    # Keep the expected fields if they are present in the API response.
    df = df.reindex(columns=required_columns)

    df = df.rename(columns={
        "country.id": "country_id",
        "country.value": "country_value",
        "indicator.id": "indicator_id",
        "indicator.value": "indicator_name",
        "date": "year"
    })

    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df = df[df["year"] >= START_YEAR].copy()
    df["year"] = df["year"].astype("Int64")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    return df


category_dataframes = {}

for category, indicator_codes in indicator_groups.items():
    category_frames = []

    for indicator_code in indicator_codes:
        indicator_df = fetch_indicator(indicator_code)

        if not indicator_df.empty:
            category_frames.append(indicator_df)

    if category_frames:
        category_dataframes[category] = pd.concat(
            category_frames,
            ignore_index=True
        )
    else:
        category_dataframes[category] = pd.DataFrame(columns=[
            "country_id",
            "country_value",
            "indicator_id",
            "indicator_name",
            "year",
            "value"
        ])


# ------------------------------------------------------------
# 5. Create the 7 Power BI tables
# ------------------------------------------------------------

def merge_country_details(indicator_df):
    """Add country attributes to an indicator DataFrame."""
    if indicator_df.empty:
        return indicator_df.copy()

    return indicator_df.merge(
        countries,
        on="country_id",
        how="inner"
    )


economic = merge_country_details(
    category_dataframes["economic_activity_growth"]
)

labour_market = merge_country_details(
    category_dataframes["labour_market_indicators"]
)

trade = merge_country_details(
    category_dataframes["trade_globalization"]
)

poverty = merge_country_details(
    category_dataframes["poverty_inequality"]
)

environment = merge_country_details(
    category_dataframes["environmental_indicators"]
)

health = merge_country_details(
    category_dataframes["health_indicators"]
)

technology = merge_country_details(
    category_dataframes["technology_indicators"]
)

# Match the notebook's removal of these columns.
for table in [
    economic,
    labour_market,
    trade,
    poverty,
    environment,
    health,
    technology
]:
    table.drop(
        columns=["indicator_id", "name", "id"],
        errors="ignore",
        inplace=True
    )

# Power BI imports the DataFrames above as separate tables.
# Do not replace these DataFrame variables with CSV exports.
