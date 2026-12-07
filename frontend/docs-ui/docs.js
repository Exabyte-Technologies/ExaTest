(() => {
  const open = document.getElementById("search-open"),
    dialog = document.getElementById("search-dialog"),
    close = document.getElementById("search-close"),
    input = document.getElementById("search-input"),
    results = document.getElementById("search-results"),
    status = document.getElementById("search-status");
  let index = null,
    pending = null,
    before = null,
    generation = 0;
  const mobile = window.matchMedia("(max-width: 760px)");
  const setNavigation = () => {
    document.querySelector(".mobile-nav").open = !mobile.matches;
  };
  setNavigation();
  mobile.addListener(setNavigation);
  function shut() {
    dialog.hidden = true;
    document.body.classList.remove("searching");
    if (before) before.focus();
  }
  async function search() {
    const token = ++generation,
      query = input.value.trim().toLowerCase();
    results.textContent = "";
    if (query.length < 2) {
      status.textContent = "Enter at least two characters.";
      return;
    }
    status.textContent = "Searching…";
    try {
      if (!index) {
        if (!pending)
          pending = fetch("/docs/search-index.json")
            .then((r) => {
              if (!r.ok) throw Error();
              return r.json();
            })
            .catch((err) => {
              pending = null;
              throw err;
            });
        index = await pending;
      }
      if (token !== generation) return;
      const terms = query.split(/\s+/),
        matches = index
          .map((page) => {
            const text = page.text.toLowerCase(),
              title = page.title.toLowerCase(),
              sections = page.headings
                .map((h) => h.title.toLowerCase())
                .join(" ");
            return {
              page,
              score: terms.every(
                (term) => text.includes(term) || title.includes(term),
              )
                ? terms.reduce(
                    (score, term) =>
                      score +
                      (title.includes(term) ? 10 : 0) +
                      (sections.includes(term) ? 4 : 0) +
                      1,
                    0,
                  )
                : 0,
            };
          })
          .filter((x) => x.score > 0)
          .sort((a, b) => b.score - a.score)
          .slice(0, 20);
      status.textContent = matches.length
        ? `${matches.length} matching guides`
        : "No guides found. Try a different word or browse the sections.";
      matches.forEach(({ page }) => {
        const li = document.createElement("li"),
          a = document.createElement("a"),
          small = document.createElement("small"),
          p = document.createElement("p");
        a.href = page.url;
        a.textContent = page.title;
        small.textContent = page.section;
        const pos = Math.max(0, page.text.toLowerCase().indexOf(terms[0]) - 45);
        p.textContent =
          (pos ? "…" : "") + page.text.slice(pos, pos + 180) + "…";
        li.append(small, a, p);
        results.append(li);
      });
    } catch {
      status.textContent =
        "Search could not load. You can still browse every section. Change your search to retry.";
    }
  }
  function show() {
    before = document.activeElement;
    dialog.hidden = false;
    document.body.classList.add("searching");
    input.focus();
    void search();
  }
  open.disabled = false;
  open.addEventListener("click", show);
  close.addEventListener("click", shut);
  dialog.addEventListener("click", (e) => {
    if (e.target === dialog) shut();
  });
  input.addEventListener("input", search);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !dialog.hidden) {
      e.preventDefault();
      shut();
    }
    if (
      e.key === "/" &&
      dialog.hidden &&
      !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "")
    ) {
      e.preventDefault();
      show();
    }
    if (e.key === "Tab" && !dialog.hidden) {
      const nodes = [...dialog.querySelectorAll("button,input,a[href]")],
        first = nodes[0],
        last = nodes[nodes.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  });
  document
    .getElementById("print-page")
    .addEventListener("click", () => window.print());
  document.querySelectorAll("pre").forEach((pre) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "code-copy";
    button.textContent = "Copy code";
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(
          pre.querySelector("code").textContent,
        );
        button.textContent = "Copied";
      } catch {
        button.textContent = "Select the code to copy";
      }
      setTimeout(() => (button.textContent = "Copy code"), 2000);
    });
    pre.append(button);
  });
})();
