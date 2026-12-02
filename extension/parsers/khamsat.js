(() => {
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const randomDelay = (minMs = 1600, maxMs = 2800) =>
    Math.floor(Math.random() * (maxMs - minMs + 1)) + minMs;

  function cleanText(value) {
    return (value || "").replace(/\s+/g, " ").trim();
  }

  function detectBlock(doc = document) {
    const title = cleanText(doc.title).toLowerCase();
    const bodyText = cleanText(doc.body ? doc.body.innerText : "").toLowerCase();
    const hasTurnstile = Boolean(
      doc.querySelector(
        'iframe[src*="challenges.cloudflare.com"], .cf-turnstile, #challenge-running, #cf-wrapper'
      )
    );
    const hasChallengePhrase =
      title.includes("just a moment") ||
      title.includes("attention required") ||
      bodyText.includes("verify you are human") ||
      bodyText.includes("checking your browser") ||
      bodyText.includes("access denied");

    return hasTurnstile || hasChallengePhrase;
  }

  function extractListings() {
    if (detectBlock(document)) {
      return {
        blocked: true,
        reason: "ظهرت صفحة تحقق Cloudflare على تبويب خمسات. يرجى فتح التبويب في Brave لإتمام التحقق.",
        items: [],
      };
    }

    const itemsMap = new Map();
    const rows = Array.from(
      document.querySelectorAll("tr.forum_post, .forum_post, table.table tr, .community-post")
    );

    for (const row of rows) {
      const linkEl =
        row.querySelector('h3 a[href*="/community/requests/"]') ||
        row.querySelector('a[href*="/community/requests/"]');
      if (!linkEl) continue;

      const href = linkEl.getAttribute("href") || "";
      const match = href.match(/\/community\/requests\/(\d+)/);
      if (!match) continue;

      const externalId = match[1];
      if (itemsMap.has(externalId)) continue;

      const title = cleanText(linkEl.textContent);
      if (!title) continue;

      const fullUrl = new URL(href, window.location.origin).href;
      const authorEl = row.querySelector('a[href*="/user/"], .user');
      const timeEl = row.querySelector("time");

      let repliesCount = "";
      const metaNodes = Array.from(row.querySelectorAll("li, span, td"));
      for (const node of metaNodes) {
        const txt = cleanText(node.textContent);
        if (txt.includes("تعليق") || txt.includes("رد")) {
          repliesCount = txt;
          break;
        }
      }

      itemsMap.set(externalId, {
        platform: "khamsat",
        external_id: externalId,
        url: fullUrl,
        title,
        snippet: "",
        posted_at_text: cleanText(timeEl ? timeEl.textContent : ""),
        offers_count: repliesCount,
        author: cleanText(authorEl ? authorEl.textContent : ""),
        budget: "",
      });
    }

    // Fallback scan if table structure changes
    if (itemsMap.size === 0) {
      const anchors = Array.from(document.querySelectorAll('a[href*="/community/requests/"]'));
      for (const a of anchors) {
        const href = a.getAttribute("href") || "";
        const match = href.match(/\/community\/requests\/(\d+)/);
        if (!match) continue;

        const externalId = match[1];
        const title = cleanText(a.textContent);
        if (!title || title.length < 8 || itemsMap.has(externalId)) continue;

        itemsMap.set(externalId, {
          platform: "khamsat",
          external_id: externalId,
          url: new URL(href, window.location.origin).href,
          title,
          snippet: "",
          posted_at_text: "",
          offers_count: "",
          author: "",
          budget: "",
        });
      }
    }

    return {
      blocked: false,
      reason: "",
      items: Array.from(itemsMap.values()),
    };
  }

  function extractDetailFromDoc(doc, baseItem) {
    const bodyEl =
      doc.querySelector(".discussion-content") ||
      doc.querySelector(".post-content") ||
      doc.querySelector(".replace_urls") ||
      doc.querySelector(".card-body article") ||
      doc.querySelector("article.post, article");

    let description = cleanText(bodyEl ? bodyEl.innerText || bodyEl.textContent : "");
    if (!description) {
      const metaDesc = doc.querySelector('meta[name="description"]');
      description = cleanText(metaDesc ? metaDesc.getAttribute("content") : "");
    }

    const timeEl = doc.querySelector("time");
    const postedAt = baseItem.posted_at_text || cleanText(timeEl ? timeEl.textContent : "");

    return {
      ...baseItem,
      description,
      skills: [],
      posted_at_text: postedAt,
      hire_rate: "",
    };
  }

  async function fetchDetails(candidates) {
    const enriched = [];
    for (let i = 0; i < candidates.length; i++) {
      const item = candidates[i];
      if (i > 0) {
        await sleep(randomDelay());
      }
      try {
        const resp = await fetch(item.url, { credentials: "include" });
        if (!resp.ok) {
          enriched.push({ ...item, description: "", skills: [], hire_rate: "" });
          continue;
        }
        const html = await resp.text();
        const doc = new DOMParser().parseFromString(html, "text/html");
        if (detectBlock(doc)) {
          return {
            blocked: true,
            reason: "ظهر تحقق Cloudflare أثناء قراءة تفاصيل الطلب على خمسات.",
            items: enriched,
          };
        }
        enriched.push(extractDetailFromDoc(doc, item));
      } catch (_err) {
        enriched.push({ ...item, description: "", skills: [], hire_rate: "" });
      }
    }
    return { blocked: false, reason: "", items: enriched };
  }

  window.__RADAR_KHAMSAT__ = {
    extractListings,
    fetchDetails,
  };
})();
