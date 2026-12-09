(() => {
  const parser = window.markdownit({ html: false, breaks: true });
  parser.validateLink = url => /^https?:\/\//i.test(url);
  parser.renderer.rules.image = (tokens, index) => parser.utils.escapeHtml(tokens[index].content);
  const delimiters = [["$$", "$$", true], ["\\[", "\\]", true], ["\\(", "\\)", false], ["$", "$", false]];
  parser.inline.ruler.before("escape", "covenant_math", (state, silent) => {
    const { src, pos, posMax } = state;
    const delimiter = delimiters.find(([open]) => src.startsWith(open, pos));
    if (!delimiter) return false;
    const [open, close, display] = delimiter;
    const start = pos + open.length;
    if (open === "$" && /\s/.test(src.charAt(start))) return false;

    for (let end = start; end < posMax; end++) {
      if (src.startsWith(close, end) && end + close.length <= posMax) {
        const source = src.slice(start, end);
        if (!source.trim() || (open === "$" && (/\s$/.test(source) || /[\d$]/.test(src.charAt(end + 1))))) return false;
        if (!silent) {
          const token = state.push("covenant_math", "", 0);
          token.content = source;
          token.meta = { display, original: src.slice(pos, end + close.length) };
        }
        state.pos = end + close.length;
        return true;
      }
      if (src[end] === "\\") end++;
      else if (!display && src[end] === "\n") return false;
    }
    return false;
  });
  parser.renderer.rules.covenant_math = (tokens, index) => {
    const { content, meta } = tokens[index];
    const escape = parser.utils.escapeHtml;
    return `<span class="math-source" data-tex="${escape(content)}" data-display="${meta.display}">${escape(meta.original)}</span>`;
  };
  const recent = new WeakMap();
  const settleMs = 650;

  window.renderCovenantMarkdown = (body, text, animate = false) => {
    const template = document.createElement("template");
    template.innerHTML = parser.render(text);
    const fragment = template.content;
    const visible = fragment.textContent;
    body.classList.add("formatted-message");

    if (animate && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const now = performance.now();
      const last = recent.get(body);
      const oldText = last?.text || "";
      let common = 0;
      while (common < visible.length && common < oldText.length && visible[common] === oldText[common]) common++;
      const ranges = (last?.ranges || [])
        .filter(range => now - range.time < settleMs && range.start < common)
        .map(range => ({ ...range, end: Math.min(common, range.end) }));
      if (common < visible.length) ranges.push({ start: common, end: visible.length, time: now });
      if (ranges.length) highlight(fragment, ranges, now);
      recent.set(body, { text: visible, ranges });
    } else {
      recent.delete(body);
    }

    for (const math of fragment.querySelectorAll(".math-source")) {
      const { tex, display } = math.dataset;
      try {
        const rendered = document.createElement("span");
        rendered.className = display === "true" ? "math-display" : "math-inline";
        rendered.dir = "ltr";
        window.katex.render(tex, rendered, { displayMode: display === "true", trust: false, maxSize: 20 });
        math.replaceWith(rendered);
      } catch {
        // Keep the original text for incomplete or unsupported equations.
      }
    }
    body.replaceChildren(fragment);
  };

  function highlight(fragment, ranges, now) {
    const walker = document.createTreeWalker(fragment, NodeFilter.SHOW_TEXT);
    const pieces = [];
    let offset = 0;
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      pieces.push({ node, start: offset, end: offset + node.length });
      offset += node.length;
    }
    for (const { node, start, end } of pieces) {
      for (const range of [...ranges].reverse()) {
        const first = Math.max(start, range.start);
        const last = Math.min(end, range.end);
        if (first >= last) continue;
        node.splitText(last - start);
        const target = node.splitText(first - start);
        const glow = document.createElement("span");
        glow.className = "reply-settling";
        glow.style.animationDelay = `-${now - range.time}ms`;
        target.replaceWith(glow);
        glow.append(target);
        glow.addEventListener("animationend", () => glow.replaceWith(target), { once: true });
      }
    }
  }
})();
