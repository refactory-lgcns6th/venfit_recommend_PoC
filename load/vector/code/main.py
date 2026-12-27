"""Embed refined definitions and persist them in ChromaDB."""

from Rec.load.vector.code.utils.embed_definitions import embed_definitions


def main() -> None:
    embed_definitions()


if __name__ == "__main__":
    main()
