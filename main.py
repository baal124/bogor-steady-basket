import os
import shutil
import sys

def main():
    bot_dir = os.environ.get("MAKEFUN_BOT_DIR", "/bot")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    
    src = os.path.join(bot_dir, "PREDICTED.json")
    dst_dir = output_dir
    dst = os.path.join(dst_dir, "PREDICTED.json")
    
    try:
        if not os.path.exists(dst_dir):
            os.makedirs(dst_dir, exist_ok=True)
        shutil.copy2(src, dst)
    except OSError as e:
        sys.stderr.write(f"Error: {e}\n")
        sys.exit(1)

if __name__ == "__main__":
    main()
