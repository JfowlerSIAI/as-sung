"""python3 -m as_sung <tool> ..."""
import importlib
import sys

TOOLS = {
    "score": "read a planned score: key, tempo, chords, the tune, and every bar",
    "phrase": "change a few bars of it, and check that nothing else in the score moved",
    "hear": "write down the words sung in a recording, with their times (needs a package and a model)",
    "compare": "list the places where the sheet and those words differ",
    "page": "make a page of sentences that can be touched and heard",
    "ear": "have a recording heard by a model that can hear (sends sound to OpenAI, only with --send)",
}


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print("python3 -m as_sung <tool> --help\n\n" + "\n".join(f"  {k:<9}{v}" for k, v in TOOLS.items()))
        return 0
    if args[0] not in TOOLS:
        sys.exit(f"no tool called {args[0]}. There are: {', '.join(TOOLS)}")
    return importlib.import_module(f".{args[0]}", __package__).main(args[1:])


if __name__ == "__main__":
    sys.exit(main())
