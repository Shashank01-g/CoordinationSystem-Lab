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

import click
from config_manager import EtcdConfigManager
from termcolor import cprint

@click.group()
@click.option("--host", default="localhost", help="etcd server host (default: localhost)")
@click.option("--port", default=2379, type=int, help="etcd server port (default: 2379)")
@click.pass_context
def cli(ctx, host, port):
    """
    etcd-backed Configuration Manager CLI.
    Supports real-time watcher with prefix, revision checking, and change diffs.
    """
    ctx.ensure_object(dict)
    ctx.obj['host'] = host
    ctx.obj['port'] = port

@cli.command(name="set-config")
@click.argument("key_value_pair", required=True)
@click.pass_context
def set_config(ctx, key_value_pair):
    """
    Set a configuration key-value pair.
    
    Format: key=value
    E.g. database.host=localhost
    
    If the key does not start with /config, it will be automatically
    prepended (e.g. database.host becomes /config/database.host).
    """
    if "=" not in key_value_pair:
        raise click.BadParameter("Format must be key=value (e.g., db.host=localhost)")
    
    key, value = key_value_pair.split("=", 1)
    key = key.strip()
    value = value.strip()
    
    if not key:
        raise click.BadParameter("Key cannot be empty.")
        
    try:
        manager = EtcdConfigManager(host=ctx.obj['host'], port=ctx.obj['port'])
        manager.set_config(key, value)
    except Exception as e:
        cprint(f"Error: {e}", "red")

@cli.command(name="delete-config")
@click.argument("key", required=True)
@click.pass_context
def delete_config(ctx, key):
    """
    Delete a configuration key.
    
    E.g. database.host
    
    If the key does not start with /config, it will be automatically
    prepended.
    """
    try:
        manager = EtcdConfigManager(host=ctx.obj['host'], port=ctx.obj['port'])
        manager.delete_config(key)
    except Exception as e:
        cprint(f"Error: {e}", "red")

@cli.command(name="watch")
@click.argument("prefix", default="/config")
@click.option("--start-revision", type=int, default=None, help="Specific etcd revision to start watching from.")
@click.option("--resume/--no-resume", default=True, help="Resume watching from the last seen revision persisted in state file.")
@click.pass_context
def watch(ctx, prefix, start_revision, resume):
    """
    Watch configuration changes under a prefix in real-time.
    
    Default prefix is /config. Shows real-time changes, including addition,
    modification (diff), and deletion of keys along with revision numbers.
    """
    try:
        manager = EtcdConfigManager(host=ctx.obj['host'], port=ctx.obj['port'])
        manager.watch_prefix(prefix=prefix, start_revision=start_revision, resume=resume)
    except Exception as e:
        cprint(f"Error starting watch: {e}", "red")

if __name__ == "__main__":
    cli(obj={})
