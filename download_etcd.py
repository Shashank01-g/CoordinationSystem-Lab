import os
import sys
import urllib.request
import zipfile
import shutil

URL = "https://github.com/etcd-io/etcd/releases/download/v3.5.15/etcd-v3.5.15-windows-amd64.zip"
ZIP_FILE = "etcd.zip"
EXTRACT_DIR = "etcd_extracted"

def download_file(url, dest):
    print(f"Downloading etcd from {url}...")
    try:
        urllib.request.urlretrieve(url, dest)
        print("Download complete.")
    except Exception as e:
        print(f"Error downloading file: {e}")
        sys.exit(1)

def extract_zip(zip_path, dest_dir):
    print(f"Extracting {zip_path} to {dest_dir}...")
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(dest_dir)
        print("Extraction complete.")
    except Exception as e:
        print(f"Error extracting zip: {e}")
        sys.exit(1)

def main():
    # 1. Download
    if not os.path.exists(ZIP_FILE):
        download_file(URL, ZIP_FILE)
    else:
        print(f"{ZIP_FILE} already exists, skipping download.")

    # 2. Extract
    if os.path.exists(EXTRACT_DIR):
        shutil.rmtree(EXTRACT_DIR)
    extract_zip(ZIP_FILE, EXTRACT_DIR)

    # 3. Locate and move binaries
    # Find etcd.exe and etcdctl.exe in extracted folder
    found_etcd = False
    for root, dirs, files in os.walk(EXTRACT_DIR):
        if "etcd.exe" in files and "etcdctl.exe" in files:
            shutil.copy(os.path.join(root, "etcd.exe"), "etcd.exe")
            shutil.copy(os.path.join(root, "etcdctl.exe"), "etcdctl.exe")
            print("Moved etcd.exe and etcdctl.exe to project root.")
            found_etcd = True
            break

    if not found_etcd:
        print("Could not find etcd.exe and etcdctl.exe in extracted archive.")
        sys.exit(1)

    # 4. Clean up
    print("Cleaning up temporary files...")
    try:
        os.remove(ZIP_FILE)
        shutil.rmtree(EXTRACT_DIR)
        print("Cleanup complete!")
    except Exception as e:
        print(f"Cleanup warning: {e}")

    print("\nSUCCESS! You can now start etcd server by running: .\\etcd.exe")

if __name__ == "__main__":
    main()
