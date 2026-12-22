from pathlib import Path

# Target directory containing the extracted .md files
TARGET_DIR = Path("./data/Kievlyanin_1917")
# Name of the combined output file
OUTPUT_FILE = "combined_notes_Kievlyanin_1917.md"


def combine_md_files(root_dir: Path, output_filename: str):
    root_dir = root_dir.resolve()
    output_path = root_dir / output_filename

    # Collect all .md files in root directory, ignoring the output file itself
    md_files = sorted(
        [f for f in root_dir.glob("*.md") if f.name != output_filename]
    )

    if not md_files:
        print("No .md files found to merge.")
        return

    with open(output_path, "w", encoding="utf-8") as outfile:
        for md_file in md_files:
            # Write a visual section break and file label
            outfile.write(f"# File: {md_file.name}\n\n")

            content = md_file.read_text(encoding="utf-8").strip()
            outfile.write(content)

            # Add separation between combined files
            outfile.write("\n\n---\n\n")
            print(f"Appended: {md_file.name}")

    print(f"\nSuccessfully combined {len(md_files)} file(s) into '{output_filename}'.")


if __name__ == "__main__":
    combine_md_files(TARGET_DIR, OUTPUT_FILE)