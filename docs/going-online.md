# Going online

This gives your apps and the dashboard public addresses through a free Cloudflare tunnel, without
opening ports on your router. You need a domain that uses Cloudflare's name servers.

1. In Cloudflare, open **Zero Trust**, then **Networks**, **Tunnels**, and create a tunnel. Run the
   command it shows on your server. If you already have a tunnel, use that one.
2. Add a public hostname to the tunnel: `*` as the subdomain, your domain, type **HTTP** and address
   `localhost:7080`.
3. In the domain's **DNS** settings, add a **CNAME** record with the name `*` and the target
   `TUNNEL-ID.cfargotunnel.com`, proxied. Cloudflare does not add this one by itself.
4. Run the installer with your domain: `sudo bash cheesecake-install.sh your.domain --portal`.
5. Open `https://portal.your.domain`.

Leave **Bot Fight Mode** off for this domain. It would turn away the `ch` command.

If you change the domain, also change it in `cli/src/cheesecake_cli/default_server.py`, so `ch login`
finds your server by itself.
