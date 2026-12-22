from pathlib import Path
import shutil

# Target directory where subfolders live
TARGET_DIR = Path("./data/KM_1918")


def extract_md_files(root_dir: Path):
    root_dir = root_dir.resolve()

    # Track moved files to report summary
    moved_count = 0

    # Search for all .md files inside subdirectories (excluding root itself)
    for md_file in root_dir.rglob("*.md"):
        # Ensure the file is inside a subfolder, not already in root_dir
        if md_file.parent != root_dir:
            destination = root_dir / md_file.name

            # Handle duplicate file names in the target directory
            counter = 1
            while destination.exists():
                destination = root_dir / f"{md_file.stem}_{counter}{md_file.suffix}"
                counter += 1

            shutil.move(str(md_file), str(destination))
            print(f"Moved: {md_file.relative_to(root_dir)} -> {destination.name}")
            moved_count += 1

    print(f"\nFinished. Moved {moved_count} file(s) to '{root_dir.name}'.")


if __name__ == "__main__":
    extract_md_files(TARGET_DIR)
