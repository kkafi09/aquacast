"""Generate a self-contained Coolify Dockerfile from committed application files."""

import argparse
import base64
import io
import lzma
import re
import subprocess
import tarfile


def production_proxy(template):
    # resolve the api at request time so nginx survives backend redeployments
    settings = """    resolver 127.0.0.11 valid=30s ipv6=off;
    set $api_host api-aquacast.kafi.gg;
    proxy_ssl_server_name on;
    proxy_ssl_name $api_host;
    proxy_ssl_verify on;
    proxy_ssl_verify_depth 4;
    proxy_ssl_trusted_certificate /etc/ssl/certs/ca-certificates.crt;
"""
    # disable local importer routes in read-only production deployment
    stripped = re.sub(
        r"    location /imports/ \{.*?\n    \}\n",
        "    location /imports/ {\n        return 404;\n    }\n",
        template,
        flags=re.S,
    )
    return (
        stripped.replace("    listen 80;", "    listen 80;\n" + settings)
        .replace("http://${BACKEND_HOST}:${BACKEND_PORT}", "https://$api_host")
        .replace("proxy_set_header Host $host;", "proxy_set_header Host $api_host;")
    )


def compact(folder):
    files = (
        [
            "package.json",
            "bun.lock",
            "public",
            "src",
            "tsconfig.json",
            "vite.config.ts",
            "index.html",
            "nginx.conf.template",
        ]
        if folder == "frontend"
        else ["app", "uv.lock", "pyproject.toml"]
    )
    tar = subprocess.check_output(["git", "archive", "HEAD:" + folder, *files])
    out = io.BytesIO()
    with (
        tarfile.open(fileobj=io.BytesIO(tar)) as t,
        tarfile.open(fileobj=out, mode="w") as z,
    ):
        for f in t:
            if f.isfile() and f.name not in (
                "src/api/schema.d.ts",
                "src/routeTree.gen.ts",
            ):
                f.mtime = 0
                f.pax_headers = {}
                data = t.extractfile(f).read()
                if f.name == "nginx.conf.template":
                    data = production_proxy(data.decode()).encode()
                    f.size = len(data)
                z.addfile(f, io.BytesIO(data))
    src = base64.b85encode(lzma.compress(out.getvalue(), preset=9)).decode()
    df = subprocess.check_output(
        ["git", "show", f"HEAD:{folder}/Dockerfile"], text=True
    )
    stage = (
        "FROM python:3.12-slim AS src\nWORKDIR /src\nRUN printf '%s' '"
        + src[:48000]
        + "' > /tmp/part\nRUN printf '%s' '"
        + src[48000:]
        + "' >> /tmp/part && cat /tmp/part | python -c 'import base64,lzma,sys;sys.stdout.buffer.write(lzma.decompress(base64.b85decode(sys.stdin.buffer.read().strip())))' | tar xf -\n"
    )
    if folder == "frontend":
        return stage + df.replace(
            "COPY package.json bun.lock ./", "COPY --from=src /src/ ./"
        ).replace("COPY . .", "").replace(
            "RUN bun run build", "RUN bun run gen:routes && bun run vite build"
        ).replace(
            "COPY nginx.conf.template", "COPY --from=build /app/nginx.conf.template"
        )
    return stage + df.replace(
        "COPY pyproject.toml uv.lock ./", "COPY --from=src /src/ ./"
    ).replace("COPY app ./app", "")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", choices=["backend", "frontend"])
    dockerfile = compact(parser.parse_args().folder)
    if len(base64.b64encode(dockerfile.encode())) > 129000:
        parser.error("Dockerfile exceeds the inline deployment limit")
    print(dockerfile, end="")
