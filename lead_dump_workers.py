from playwright.sync_api import sync_playwright

def dump_worker(name: str, port: int):
    print(f"\n================ {name} (port {port}) ================")
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(f"http://localhost:{port}")
            for ctx in browser.contexts:
                for page in ctx.pages:
                    if "gemini.google.com" in page.url:
                        data = page.evaluate("""() => {
                            const resps = Array.from(document.querySelectorAll('model-response'));
                            const last = resps.length ? resps[resps.length - 1].innerText.trim() : '(empty)';
                            const busy = !!document.querySelector('button[aria-label*="Stop" i]');
                            return { busy, count: resps.length, last };
                        }""")
                        print(f"busy={data['busy']} total_responses={data['count']} len={len(data['last'])}")
                        print(data["last"][:2500])
                        browser.close()
                        return
            browser.close()
            print("No gemini tab found")
    except Exception as e:
        print(f"Error: {e}")

dump_worker("WORKER 1", 9222)
dump_worker("WORKER 2", 9223)
