# Distributed Systems: etcd-Backed Configuration Manager

An **etcd-backed configuration manager** built in Python. This project demonstrates core distributed systems concepts including **state synchronization**, **event-driven updates (pub/sub via watches)**, **revision tracking**, and **fault-tolerance (reconnection and state resumption)**.

---

## 🌟 Key Features

1. **Key Range Watcher with Prefix**: Watch for any changes (creation, modification, deletion) to configurations located under the `/config` prefix (e.g. `/config/db.host`, `/config/api.port`).
2. **Real-time Diffs**: Watchers automatically compute and print a colorized visual diff (`+` for additions/modifications in green, `-` for modifications/deletions in red) showing exactly what changed, along with the modification revision numbers.
3. **Revision Checking (Event Reliability)**: Watchers track the last seen revision and persist it to a local file. If a watcher is disconnected or stopped:
   - It can resume watching from `last_seen_revision + 1`.
   - Any modifications made while the watcher was offline are retrieved in order, ensuring **no events are missed**.
4. **Command Line Interface (CLI)**: Simple, structured CLI built using `click` to mutate state and watch changes.

---

## 🛠️ Technology Stack (Mandatory Tools Used)
- **`etcd`**: Distributed, reliable key-value store for shared configuration.
- **`etcd3` Python library**: The official gRPC-based client interface for Python.
- **`click`**: For constructing clean, user-friendly CLI commands.
- **`termcolor`**: For printing colorized diffs and revision metadata.

---

## 📂 Project Structure
- `download_etcd.py`: Automatic download and extraction script for Windows etcd binaries.
- `config_manager.py`: Core logic for etcd connection, cache diffs, and the watch loop.
- `cli.py`: Click CLI entry point.
- `requirements.txt`: Python package requirements.
- `etcd.exe` & `etcdctl.exe` (Downloaded): The etcd server and client command-line tools.

---

## 🚀 Setup & Execution Guide

Follow these steps to set up and run the project:

### Step 1: Create Virtual Environment & Install Dependencies
Open a PowerShell or Command Prompt window in the project directory (`c:\Users\shash\Downloads\DSHackathon`) and run:
```powershell
# Create virtual environment
python -m venv .venv

# Activate virtual environment
.venv\Scripts\Activate.ps1   # PowerShell
# or
.venv\Scripts\activate.bat   # Command Prompt

# Install python dependencies
pip install -r requirements.txt
```

### Step 2: Download and Run etcd Server
If you haven't run the download script yet, run:
```powershell
python download_etcd.py
```
This extracts `etcd.exe` to the root folder. Now, start the `etcd` server:
```powershell
# Run the etcd server locally on port 2379 (keep this window open)
.\etcd.exe
```

---

## 💻 Demo Script (Step-by-Step)

To present the demo, open **at least 3 terminal windows** (all with virtual environment activated):

### Terminal 1: The Watcher Process
Start a watcher process to monitor configurations under the default `/config` prefix:
```powershell
.venv\Scripts\python cli.py watch /config
```
*Observe*: The watcher will connect to `etcd`, print the initial configuration state, and output:
`Watching for changes under '/config' starting at Revision ...`

### Terminal 2: The Mutator Process (Adding & Updating configs)
In another terminal, set configuration keys:

1. **Add a configuration**:
   ```powershell
   .venv\Scripts\python cli.py set-config database.host=localhost
   ```
   *Watch in Terminal 1*: The watcher prints a green addition diff:
   ```diff
   [REV <rev>] ADDED: /config/database.host
     + localhost
   ```

2. **Modify a configuration**:
   ```powershell
   .venv\Scripts\python cli.py set-config database.host=127.0.0.1
   ```
   *Watch in Terminal 1*: The watcher computes a modification diff:
   ```diff
   [REV <rev>] MODIFIED: /config/database.host
     - localhost
     + 127.0.0.1
   ```

### Terminal 3: The Second Watcher Process
Run a second watcher in Terminal 3:
```powershell
.venv\Scripts\python cli.py watch /config
```
*Observe*: This watcher reads the current configuration state (showing `database.host: 127.0.0.1`) and waits for updates.

### Terminal 2: Delete a configuration
In the mutator terminal, run:
```powershell
.venv\Scripts\python cli.py delete-config database.host
```
*Observe in Terminal 1 & 3*: Both watchers instantly receive a deletion event and print a red diff:
```diff
[REV <rev>] DELETED: /config/database.host
  - 127.0.0.1
```

---

## ⚡ Verifying Revision Checking (No Missed Events)

One of the key requirements of this distributed systems project is ensuring that a watcher does not miss configuration events while it is disconnected. Here is how to prove it:

1. **Stop the Watcher**: In Terminal 1, press `Ctrl+C` to terminate the watcher. Note the last revision number printed (e.g., `Revision 10`).
2. **Perform Offline Updates**: In Terminal 2 (mutator), make a series of configuration changes while the watcher is shut down:
   ```powershell
   .venv\Scripts\python cli.py set-config app.port=8080
   .venv\Scripts\python cli.py set-config app.port=9090
   .venv\Scripts\python cli.py set-config app.env=production
   ```
3. **Restart the Watcher**: Restart the watcher with the resume flag (active by default):
   ```powershell
   .venv\Scripts\python cli.py watch /config
   ```
   *Observe*: 
   - The watcher detects the saved state file `.last_seen_rev_config` and starts watching from the next revision (e.g. `Revision 11`).
   - The watcher immediately receives all the changes made while it was offline (`app.port = 8080`, then `app.port = 9090`, then `app.env = production`) **in exact chronological order**, displaying the correct diffs for each.
   - This proves that **revision checking avoids missing events**!
