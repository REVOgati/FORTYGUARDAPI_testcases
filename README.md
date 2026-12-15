# FortyGuard Heatmap API Local Test

Local script for testing FortyGuard's async `/v1/heatmap` submission and `/v1/status/{activity_id}` polling flow in VS Code and comparing output against the Temperature Dashboard.

## Setup

1. Create and activate a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1

2. Installing the requirements in my venv

3. A .env file to locally store the fortyguard API key

4. Writing the script based on FortyGuardAPI to get temp readings for a section of Austin, Texas; and outputting in a .json file in the repo's root directory
