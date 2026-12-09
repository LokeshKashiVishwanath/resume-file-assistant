# Resume File Assistant

A standalone Python project that reads and searches resume files, lists files in a folder, writes summary files, and demonstrates LLM function/tool calling through OpenRouter.

## Features

- Read PDF, TXT, and DOCX resumes and return extracted text plus metadata.
- List files in a directory and optionally filter by extension.
- Search file content case-insensitively and return matching text with context.
- Write text files and create missing parent directories.
- Let an LLM request tools using JSON schemas, while Python validates and executes those requests.
- Return structured error results for common file and tool failures.

## Project structure

```text
llm-file-assistant/
├── fs_tools.py              # File operations and tool schemas/dispatch
├── llm_file_assistant.py    # OpenRouter client and tool-calling loop
├── requirements.txt         # Python dependencies
├── resumes/                 # Resume files to inspect
└── summaries/               # Summary files created by the assistant
If you have tests or a sample generator, include test_fs_tools.py and make_samples.py in the project as well.

Requirements
Python 3.10 or later
An OpenRouter API key
An OpenRouter model available to your account that supports tool calling
Setup in VS Code
Open the project folder in VS Code and select its integrated terminal.

Create a virtual environment:

python -m venv .venv
Activate it in Windows PowerShell:

.venv\Scripts\Activate.ps1
If PowerShell prevents environment activation, either adjust your local execution policy according to your organization's guidance or run the virtual environment's Python directly:

.venv\Scripts\python.exe -m pip install -r requirements.txt
Install packages (with the environment activated):

python -m pip install -r requirements.txt
Example requirements.txt:

openai>=1.30
pypdf>=4.0
python-docx>=1.1
Add any other packages required by your actual code or tests.

Configure OpenRouter
The current OpenAIClient reads these environment variables:

OPENAI_BASE_URL: https://openrouter.ai/api/v1
OPENAI_MODEL: defaults to openai/gpt-4o-mini if not set
OPENAI_API_KEY: your OpenRouter key
Set them in the same PowerShell terminal where you run the program. These settings last for that terminal session:

$env:OPENAI_BASE_URL = "https://openrouter.ai/api/v1"
$env:OPENAI_MODEL = "openai/gpt-4o-mini"


