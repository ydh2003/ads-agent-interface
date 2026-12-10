# SSH and ADS profiles

Use OpenSSH for host aliases, user and optional jump hosts. Start with [the SSH example](../assets/ssh_config.example). On the client, resolve the selected alias and verify the returned identity.

```sh
ssh -F "$ssh_config" "$ssh_alias" 'hostname; id -un'
```

Create a private shell profile on the Linux server using [the ADS example](../assets/ads-profile.example.sh). Set `HPEESOF_DIR` to the exact installation. Include the site's approved license environment and that installation's library path for both `hpeesofsimScript` and `dsdump`. Some setups only define the license in interactive shell startup. Verify its presence in the shell that will run the task, without printing its value. For Python, configure the matching bundled interpreter and modules.

Use the same alias for staging inputs, executing commands and collecting evidence. Keep one run directory per solve and bind the GUI endpoint's reported PID and build to the same installation. Keep SSH keys, runtime profiles and project data in user-owned storage.
