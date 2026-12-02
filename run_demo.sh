#!/bin/sh
set -eu
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
fi

if [ "${1-}" = "--live" ]; then
    printf 'PDF path [demo_claims.pdf]: '
    IFS= read -r pdf_path
    if [ -z "$pdf_path" ]; then
        pdf_path=demo_claims.pdf
    fi
    printf 'Question or claim: '
    IFS= read -r question
    if [ -z "$question" ]; then
        printf 'Please enter a question or claim.\n' >&2
        exit 2
    fi
    .venv/bin/python main.py --pdf "$pdf_path" --question "$question" --open
else
    .venv/bin/python main.py --open "$@"
fi
