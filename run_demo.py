import subprocess
import time
import os

def run_cmd(args, env=None):
    print(f"Running command: {' '.join(args)}")
    result = subprocess.run(args, capture_output=True, text=True, env=env)
    print(result.stdout)
    if result.stderr:
        print(f"Stderr: {result.stderr}")
    return result

def main():
    # Set environment to force colors in termcolor (PY_COLORS=1 or FORCE_COLOR=1)
    env = os.environ.copy()
    env["FORCE_COLOR"] = "1"
    env["PY_COLORS"] = "1"

    # Ensure any previous state files are removed so we have a clean slate
    state_file = ".last_seen_rev_config"
    if os.path.exists(state_file):
        os.remove(state_file)
        print("Removed existing state file to start fresh.")

    # 1. Clean existing configs under /config first so it's clean
    print("--- Cleaning existing config keys ---")
    keys_to_clean = ["database.host", "database.port", "app.port", "app.env", "testkey"]
    python_exe = os.path.join(".venv", "Scripts", "python.exe")
    for key in keys_to_clean:
        subprocess.run([python_exe, "cli.py", "delete-config", key], capture_output=True, env=env)

    print("\n--- Starting Watcher (Session 1) ---")
    # Start watcher in background, writing output to watcher1.log
    watcher1_log = open("watcher1.log", "w", encoding="utf-8")
    watcher1 = subprocess.Popen([python_exe, "cli.py", "watch", "/config"], stdout=watcher1_log, stderr=watcher1_log, text=True, env=env)
    
    # Wait for watcher to initialize and print initial state
    time.sleep(2)

    # 2. Mutate configs
    print("\n--- Mutating Configurations (Online) ---")
    run_cmd([python_exe, "cli.py", "set-config", "database.host=localhost"], env=env)
    time.sleep(1)
    run_cmd([python_exe, "cli.py", "set-config", "database.host=127.0.0.1"], env=env)
    time.sleep(1)
    run_cmd([python_exe, "cli.py", "set-config", "database.port=5432"], env=env)
    time.sleep(1)
    run_cmd([python_exe, "cli.py", "delete-config", "database.host"], env=env)
    time.sleep(1)

    # 3. Stop Watcher 1
    print("\n--- Stopping Watcher (Simulating Disconnection) ---")
    watcher1.terminate()
    watcher1.wait()
    watcher1_log.close()
    
    # 4. Perform Offline Updates
    print("\n--- Making Offline Updates (Watcher is offline) ---")
    run_cmd([python_exe, "cli.py", "set-config", "app.port=8080"], env=env)
    run_cmd([python_exe, "cli.py", "set-config", "app.port=9090"], env=env)
    run_cmd([python_exe, "cli.py", "set-config", "app.env=production"], env=env)
    time.sleep(1)

    # 5. Start Watcher 2 (Resuming from last seen revision)
    print("\n--- Starting Watcher again (Session 2, Resuming) ---")
    watcher2_log = open("watcher2.log", "w", encoding="utf-8")
    watcher2 = subprocess.Popen([python_exe, "cli.py", "watch", "/config"], stdout=watcher2_log, stderr=watcher2_log, text=True, env=env)
    
    # Wait to catch up and play back events
    time.sleep(3)
    
    # Stop Watcher 2
    print("\n--- Stopping Watcher (Session 2) ---")
    watcher2.terminate()
    watcher2.wait()
    watcher2_log.close()

    # 6. Read and print logs
    print("\n==================================================")
    print("WATCHER SESSION 1 LOG OUTPUT:")
    print("==================================================")
    with open("watcher1.log", "r", encoding="utf-8") as f:
        print(f.read())
        
    print("\n==================================================")
    print("WATCHER SESSION 2 LOG OUTPUT (REPLAY OF OFFLINE EVENTS):")
    print("==================================================")
    with open("watcher2.log", "r", encoding="utf-8") as f:
        print(f.read())

if __name__ == "__main__":
    main()
