import os
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
import sys
import importlib

# Python 3.14 compatibility: Force ImportError for protobuf C-extensions
# so that the library falls back to pure-Python without throwing a TypeError.
_orig_import = importlib.import_module
def _custom_import(name, package=None):
    if name in ('google._upb._message', 'google.protobuf.pyext._message'):
        raise ImportError("Forced fallback to pure Python implementation")
    return _orig_import(name, package)
importlib.import_module = _custom_import

import time
import etcd3
from termcolor import colored, cprint

class EtcdConfigManager:
    def __init__(self, host="localhost", port=2379):
        self.host = host
        self.port = port
        self.client = None
        self.connect()

    def connect(self):
        """Establish a connection to the etcd server."""
        print(f"Connecting to etcd at {self.host}:{self.port}...")
        try:
            self.client = etcd3.client(host=self.host, port=self.port)
            # Test connection by fetching status or doing an empty transaction
            self.get_current_revision()
            cprint("Successfully connected to etcd!", "green")
        except Exception as e:
            cprint(f"Failed to connect to etcd: {e}", "red")
            self.client = None

    def resolve_key(self, key):
        """
        Normalize config keys to ensure they reside under the '/config/' prefix.
        E.g., 'database.host' -> '/config/database.host'
              '/db.port'       -> '/config/db.port'
              '/config/db.port'-> '/config/db.port'
        """
        if not key.startswith('/'):
            return f"/config/{key}"
        elif not key.startswith('/config'):
            # Starts with '/' but not '/config', e.g. '/db' -> '/config/db'
            return f"/config{key}"
        return key

    def get_current_revision(self):
        """Retrieve the current global cluster revision via an empty transaction using raw gRPC."""
        if not self.client:
            raise ConnectionError("Not connected to etcd.")
        import etcd3.etcdrpc as etcdrpc
        txn_request = etcdrpc.TxnRequest(compare=[], success=[], failure=[])
        txn_response = self.client.kvstub.Txn(
            txn_request,
            self.client.timeout,
            credentials=self.client.call_credentials,
            metadata=self.client.metadata
        )
        return txn_response.header.revision

    def set_config(self, key, value):
        """
        Set a configuration key-value pair in etcd.
        Automatically prepends '/config/' if not present.
        """
        etcd_key = self.resolve_key(key)
        print(f"Setting key {colored(etcd_key, 'cyan')} to '{value}'...")
        try:
            self.client.put(etcd_key, value)
            # Fetch the revision of the modification to display to the user
            _, metadata = self.client.get(etcd_key)
            cprint(f"SUCCESS: Set {etcd_key} = '{value}' at Revision {metadata.mod_revision}", "green")
            return metadata.mod_revision
        except Exception as e:
            cprint(f"Error setting configuration: {e}", "red")
            raise

    def delete_config(self, key):
        """
        Delete a configuration key from etcd.
        Automatically prepends '/config/' if not present.
        """
        etcd_key = self.resolve_key(key)
        print(f"Deleting key {colored(etcd_key, 'cyan')}...")
        try:
            # Check if key exists first to show helpful output
            val, metadata = self.client.get(etcd_key)
            if val is None:
                cprint(f"WARNING: Key {etcd_key} does not exist.", "yellow")
                return None
            
            self.client.delete(etcd_key)
            # Get new revision
            new_rev = self.get_current_revision()
            cprint(f"SUCCESS: Deleted {etcd_key} (previously: '{val.decode('utf-8')}') at Revision {new_rev}", "green")
            return new_rev
        except Exception as e:
            cprint(f"Error deleting configuration: {e}", "red")
            raise

    def get_all_configs(self, prefix):
        """Fetch all current configurations under the prefix."""
        configs = {}
        if not self.client:
            return configs
        try:
            # get_prefix returns a generator of (value, metadata) tuples
            for value, metadata in self.client.get_prefix(prefix):
                key = metadata.key.decode('utf-8')
                val = value.decode('utf-8')
                configs[key] = val
        except Exception as e:
            cprint(f"Error fetching current configs: {e}", "red")
        return configs

    def get_state_file_name(self, prefix):
        """Generate a filename to persist the last seen revision for a prefix."""
        sanitized = prefix.strip('/').replace('/', '_')
        if not sanitized:
            sanitized = "root"
        return f".last_seen_rev_{sanitized}"

    def save_last_revision(self, prefix, revision):
        """Save the last seen revision to a persistent state file."""
        filename = self.get_state_file_name(prefix)
        try:
            with open(filename, "w") as f:
                f.write(str(revision))
        except Exception as e:
            print(f"Warning: Could not save last revision to file: {e}")

    def load_last_revision(self, prefix):
        """Load the last seen revision from the persistent state file."""
        filename = self.get_state_file_name(prefix)
        if os.path.exists(filename):
            try:
                with open(filename, "r") as f:
                    content = f.read().strip()
                    if content.isdigit():
                        return int(content)
            except Exception as e:
                print(f"Warning: Could not read last revision file: {e}")
        return None

    def watch_prefix(self, prefix="/config", start_revision=None, resume=True):
        """
        Start watching for configuration changes under prefix in real-time.
        Computes diffs using a local cache and handles revision checking.
        """
        # Ensure client is connected
        if not self.client:
            self.connect()
            if not self.client:
                cprint("Could not start watch: client not connected.", "red")
                return

        # 1. Initialize local cache and determine starting revision
        local_cache = {}
        actual_start_rev = start_revision

        if actual_start_rev is not None:
            cprint(f"Starting watch from user-specified Revision {actual_start_rev}", "yellow")
        elif resume:
            saved_rev = self.load_last_revision(prefix)
            if saved_rev is not None:
                # To avoid missing events, start from the next revision after what we last saw
                actual_start_rev = saved_rev + 1
                cprint(f"Resuming watch: Found saved state. Watching from Revision {actual_start_rev}", "yellow")
            else:
                cprint("No saved revision state found. Loading current configuration...", "yellow")

        # If we didn't specify/resume from a revision, fetch current state
        if actual_start_rev is None:
            current_rev = self.get_current_revision()
            cprint(f"Current cluster revision is: {current_rev}", "cyan")
            local_cache = self.get_all_configs(prefix)
            
            # Print initial state
            cprint("\n--- Initial Configuration State ---", "magenta", attrs=["bold"])
            if not local_cache:
                print(" (No configuration keys present)")
            for k, v in local_cache.items():
                print(f"  {colored(k, 'cyan')}: {v}")
            cprint("-----------------------------------\n", "magenta", attrs=["bold"])
            
            # Start watching from the next revision after our snapshot
            actual_start_rev = current_rev + 1

        print(f"Watching for changes under '{colored(prefix, 'cyan')}' starting at Revision {colored(actual_start_rev, 'yellow')}...")
        cprint("Press Ctrl+C to stop.\n", "dark_grey")

        last_seen_revision = actual_start_rev - 1

        # Watch loop with auto-reconnection
        while True:
            try:
                # If we had a reconnect, we resume from last_seen_revision + 1
                watch_rev = last_seen_revision + 1
                events_iterator, cancel = self.client.watch_prefix(prefix, start_revision=watch_rev)
                
                for event in events_iterator:
                    # event.key and event.value are bytes, so decode them
                    key_str = event.key.decode('utf-8')
                    # Get the revision of this change
                    rev = event.mod_revision
                    last_seen_revision = rev
                    # Save it to state file for persistence
                    self.save_last_revision(prefix, rev)

                    # Import event types explicitly to match type
                    # PutEvent handles both ADD (key created) and UPDATE (key modified)
                    if isinstance(event, etcd3.events.PutEvent):
                        val_str = event.value.decode('utf-8')
                        
                        if key_str not in local_cache:
                            # 1. Key Added
                            cprint(f"[REV {rev}] ADDED: {key_str}", "green", attrs=["bold"])
                            print(colored(f"  + {val_str}", "green"))
                        else:
                            # 2. Key Modified
                            old_val = local_cache[key_str]
                            if old_val != val_str:
                                cprint(f"[REV {rev}] MODIFIED: {key_str}", "yellow", attrs=["bold"])
                                print(colored(f"  - {old_val}", "red"))
                                print(colored(f"  + {val_str}", "green"))
                            else:
                                # Value is same, but written again
                                cprint(f"[REV {rev}] TOUCHED (No Change): {key_str}", "dark_grey")
                                print(f"  = {val_str}")
                                
                        # Update local cache
                        local_cache[key_str] = val_str

                    # DeleteEvent handles deletes
                    elif isinstance(event, etcd3.events.DeleteEvent):
                        # 3. Key Deleted
                        cprint(f"[REV {rev}] DELETED: {key_str}", "red", attrs=["bold"])
                        
                        # Fetch old value from local cache if we have it
                        if key_str in local_cache:
                            old_val = local_cache[key_str]
                            print(colored(f"  - {old_val}", "red"))
                            del local_cache[key_str]
                        else:
                            print(colored("  - (unknown value)", "red"))

            except KeyboardInterrupt:
                cprint("\nStopping watcher...", "yellow")
                if 'cancel' in locals():
                    cancel()
                break
            except Exception as e:
                cprint(f"\nWatch connection interrupted: {e}", "red")
                cprint("Attempting to reconnect in 3 seconds...", "yellow")
                time.sleep(3)
                self.connect()
