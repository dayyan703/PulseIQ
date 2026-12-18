import pandas as pd
from pathlib import Path
import os
from google import genai
import re

# Load all datasets

DATA_FOLDER = Path(__file__).parent / "datasets"

dataset_names = [
    "economic",
    "labour_market",
    "trade",
    "poverty",
    "environment",
    "health",
    "technology"
]

datasets = {}

for name in dataset_names:
    file_path = DATA_FOLDER / f"{name}.csv"
    df = pd.read_csv(file_path)
    df = df.loc[:, ~df.columns.str.startswith("Unnamed")]
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    datasets[name] = df

    print(f"{name}: {df.shape[0]} rows loaded")

print("\nAll datasets loaded successfully!")

# Generate regional statistics

regional_stats = []

for name, df in datasets.items():

    df["region"] = df["region"].astype("string").str.strip()

    clean_df = df.dropna(
        subset=[
            "region",
            "indicator_name",
            "year",
            "value",
            "country_value"
        ]
    )

    clean_df = clean_df[clean_df["region"] != "Aggregates"]

    # Find the latest year for each country and indicator
    latest_years = clean_df.groupby(
        ["country_value", "indicator_name"]
    )["year"].transform("max")

    latest_df = clean_df[clean_df["year"] == latest_years]

    # Calculate regional averages
    summary = latest_df.groupby(
        ["region", "indicator_name"],
        as_index=False
    ).agg(
        average_value=("value", "mean"),
        countries_count=("country_value", "nunique"),
        earliest_year=("year", "min"),
        latest_year=("year", "max")
    )

    summary.insert(0, "category", name)

    regional_stats.append(summary)


# Combine all regional statistics
regional_summary = pd.concat(
    regional_stats,
    ignore_index=True
)

print("\nREGIONAL STATISTICS GENERATED SUCCESSFULLY!")
print(regional_summary.to_string(index=False))

# Initialize Gemini API

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Convert regional statistics into JSON
regional_data = regional_summary.to_json(orient="records", indent=2)

print("\nRegional data prepared for Gemini!")

# Prepare prompt for Gemini
prompt = f"""
You are a data analyst analyzing World Bank development indicators.

Analyze the following regional statistics and generate meaningful insights.

Your analysis should contain these four sections:

1. Regional Overview:
Give a brief overview of the development indicators across regions.

2. Key Findings:
Identify important patterns, differences, and notable observations across regions.

3. Areas of Concern:
Highlight regions or indicators that show potentially concerning values.

4. Recommendations:
Suggest practical recommendations based on the observations.

Important instructions:
- Use only the information provided in the dataset.
- Do not invent statistics or unsupported conclusions.
- The average_value represents the average across countries.
- Each country's latest available observation is used, so the year range may differ.
- Clearly mention the relevant regions and indicators.
- Keep the language simple and suitable for a Power BI dashboard.
- Do not convert, abbreviate, or assume measurement units.
- For "Labor force, total", describe average_value as the
  average country-level labour force value, NOT the total
  regional labour force.
- Do not refer to aggregate regions; they have been excluded.
- Do not describe averages as regional totals.
- All average_value figures represent unweighted averages
  across countries, not population-weighted regional averages.
- Do not interpret an average poverty rate as the percentage
  of the entire regional population living in poverty.
- Do not make causal claims or assume effects that are not
  directly measured by the dataset.
- Present recommendations as suggestions based on observed
  indicators, not as proven solutions.
- Mention that the latest available observation may differ
  by country, so comparisons may involve different years.
- Clearly distinguish measured findings from possible
  implications.
- Count the distinct regions from the supplied data accurately.
- Do not assume that the number of regions is seven.
- For trade indicators, clearly describe values as
  average country-level imports or exports, not regional totals.
- Use proper spacing and readable formatting throughout.
- Avoid combining words or shortening region names.
- Do not omit important categories when summarizing the data.  

Regional Statistics:
{regional_data}
"""

print("\nGemini prompt prepared successfully!")

# Generate AI insights using Gemini
response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=prompt
)

# Display AI-generated insights
print("\n========== AI-GENERATED INSIGHTS ==========")
print(response.text)

# Identify available regions

regions = regional_summary["region"].dropna().unique()

print("\nAvailable regions:")
for region in regions:
    print(region)

print("\nTotal regions:", len(regions))

# Generate region-wise AI insights

region_insights = []

for region in regions:

    region_data = regional_summary[
        regional_summary["region"] == region
    ]

    region_json = region_data.to_json(orient="records", indent=2)

    print(f"\nGenerating insights for: {region}")

        # Prepare region-specific prompt
    region_prompt = f"""
    You are a professional data analyst analyzing World Bank indicators.

    Analyze the development statistics for {region}.

    Generate insights using these four sections:

    1. Regional Overview:
    Provide a brief overview of this region's development indicators.

    2. Key Findings:
    Identify the most important findings across economic, labour,
    trade, poverty, environmental, health, and technology indicators.

    3. Areas of Concern:
    Highlight indicators that show potentially concerning values.

    4. Recommendations:
    Suggest practical recommendations based on the observations.

    Important instructions:
    - Analyze only the supplied region.
    - Use only the supplied data.
    - All average_value figures are unweighted averages across countries.
    - Do not describe averages as regional totals.
    - Labour force and trade values are average country-level values.
    - Do not assume or convert measurement units.
    - Latest available observations may differ by country.
    - Do not make unsupported causal claims.
    - Keep the language simple and concise for a Power BI dashboard.

    Regional Statistics:
    {region_json}
    """

    # Generate insights using Gemini
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=region_prompt
    )

    # Store generated insights
    region_insights.append({
        "region": region,
        "insights": response.text
    })

    print(f"Insights generated successfully for {region}!")

# Export region-wise AI insights

insights_df = pd.DataFrame(region_insights)

# Clean Markdown formatting from Gemini responses
def clean_insights(text):
    text = re.sub(r"(?m)^#{1,6}\s*", "", text)
    text = text.replace("**", "")
    text = re.sub(r"(?m)^\s*[-*]\s+", "• ", text)
    return text.strip()

insights_df["insights"] = insights_df["insights"].apply(clean_insights)

# Save cleaned insights to CSV
output_path = DATA_FOLDER / "ai_region_insights.csv"

insights_df.to_csv(output_path, index=False, encoding="utf-8-sig")

print("\nAll regional AI insights exported successfully!")
print("Saved at:", output_path)   