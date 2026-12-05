"""Start the review app: python -m reviewapp --output output [--input data]

Opens http://127.0.0.1:8000 in the browser. Only this computer can reach it (127.0.0.1).
"""
import argparse
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from .data import find_input_dir
from .server import create_app


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="python -m reviewapp",
                                     description="Review drafts and record staff decisions.")
    parser.add_argument("--output", default="output", help="pipeline output folder (default: output)")
    parser.add_argument("--input", help="folder with the original applications.jsonl "
                                        "(default: the one recorded in run_info.json, else ./data)")
    parser.add_argument("--db", help="decisions database file (default: <output>/decisions.db)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    output_dir = Path(args.output)
    if not (output_dir / "drafts.jsonl").is_file():
        print(f"error: {output_dir / 'drafts.jsonl'} not found. Run the pipeline first:\n"
              f"  python -m brasswork --input data --output {output_dir}", file=sys.stderr)
        return 2
    if args.input:
        input_dir = Path(args.input)
        if not (input_dir / "applications.jsonl").is_file():
            print(f"error: {input_dir / 'applications.jsonl'} not found", file=sys.stderr)
            return 2
    else:
        input_dir = find_input_dir(output_dir)
        if input_dir is None:
            print("warning: original applications not found; pass --input <data folder> "
                  "to show them. Drafts and rule results are still shown.", file=sys.stderr)

    app = create_app(output_dir, input_dir, args.db)
    url = f"http://127.0.0.1:{args.port}"
    print(f"Review app running at {url}  (press Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()  # after the server has started
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
