"""Read-only Windows adapter DNS drift warning; never rewrites network settings."""
import json
import os
import subprocess


def windows_dns_servers():
    if os.name != 'nt':
        return None
    script = (
        "$up = @(Get-NetAdapter | Where-Object {$_.Status -eq 'Up'} | "
        "Select-Object -ExpandProperty ifIndex); "
        "Get-DnsClientServerAddress | Where-Object {$_.AddressFamily -eq 2 -and "
        "$_.InterfaceIndex -in $up -and $_.ServerAddresses.Count -gt 0} | "
        "Select-Object -ExpandProperty ServerAddresses | ConvertTo-Json -Compress"
    )
    output = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
                            capture_output=True,text=True,timeout=5,check=True).stdout.strip()
    value=json.loads(output) if output else []
    return [value] if isinstance(value,str) else value


def check_dns(probe=windows_dns_servers):
    try:
        servers=probe()
    except (OSError,ValueError,subprocess.SubprocessError):
        return 'Không đọc được cấu hình DNS card mạng; hãy kiểm tra thủ công.'
    if servers is None:  # Native API does not exist on Linux tests.
        return ''
    return '' if servers and all(server == '127.0.0.1' for server in servers) else (
        'DNS card mạng không trỏ về 127.0.0.1; bộ lọc có thể bị bỏ qua.')
