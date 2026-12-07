# from dotenv import load_dotenv
# from google import genai
# import os
# load_dotenv()
# client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))          
# model = "gemini-2.5-flash"
# response = client.models.generate_content(
#                     model=model,
#                     contents="""You are a deep research assistant.\nYour task:\n- Answer ONLY using the provided context\n- Do NOT hallucinate information\n- If sources conflict, explicitly mention the disagreement\n- If evidence is weak or insufficient, clearly state uncertainty\n- Always include citations using title/domain/URL\nWhat is the GDP of India"""
#                 )

# print(response.usage_metadata)
import json, sqlite3
import pandas as pd
conn = sqlite3.connect("session.db")
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT * FROM turns").fetchall()
df = pd.DataFrame(rows)
print(df.iloc[:, 5])