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
        reason: "ظهرت صفحة تحقق Cloudflare على تبويب مستقل. يرجى فتح التبويب في Brave لإتمام التحقق.",
        items: [],
      };
    }

    const itemsMap = new Map();
    const rowNodes = Array.from(
      document.querySelectorAll("tr.project-row, .project-row, article.project-row")
    );

    for (const row of rowNodes) {
      const linkEl =
        row.querySelector('h2 a[href*="/project/"]') ||
        row.querySelector('a[href*="/project/"]');
      if (!linkEl) continue;

      const href = linkEl.getAttribute("href") || "";
      const match = href.match(/\/project\/(\d+)/);
      if (!match) continue;

      const externalId = match[1];
      if (itemsMap.has(externalId)) continue;

      const fullUrl = new URL(href, window.location.origin).href;
      const title = cleanText(linkEl.textContent);
      if (!title) continue;

      const snippetEl =
        row.querySelector(".project__brief") ||
        row.querySelector(".details-url") ||
        row.querySelector("p");
      const timeEl = row.querySelector("time");
      const metaItems = Array.from(row.querySelectorAll("ul.project__meta li, .project__meta li"));

      let author = "";
      let offersCount = "";
      let postedAt = cleanText(timeEl ? timeEl.textContent : "");

      for (const li of metaItems) {
        const txt = cleanText(li.textContent);
        if (!txt) continue;
        if (txt.includes("عرض") || txt.includes("عروض") || txt.includes("أضف أول")) {
          offersCount = txt;
        } else if (li.querySelector("time") && !postedAt) {
          postedAt = txt;
        } else if (!author && li.querySelector("a, bdi")) {
          author = txt;
        }
      }

      itemsMap.set(externalId, {
        platform: "mostaql",
        external_id: externalId,
        url: fullUrl,
        title,
        snippet: cleanText(snippetEl ? snippetEl.textContent : ""),
        posted_at_text: postedAt,
        offers_count: offersCount,
        author,
        budget: "",
      });
    }

    // Fallback scan if Hsoub changes wrapper classes
    if (itemsMap.size === 0) {
      const anchors = Array.from(document.querySelectorAll('a[href*="/project/"]'));
      for (const a of anchors) {
        const href = a.getAttribute("href") || "";
        const match = href.match(/\/project\/(\d+)/);
        if (!match) continue;
        const externalId = match[1];
        const title = cleanText(a.textContent);
        if (!title || title.length < 8 || itemsMap.has(externalId)) continue;

        itemsMap.set(externalId, {
          platform: "mostaql",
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
    const descEl =
      doc.querySelector("#project-brief-panel .text-wrapper-div") ||
      doc.querySelector("#project-brief-panel") ||
      doc.querySelector('[data-type="project-brief"]') ||
      doc.querySelector(".project__brief") ||
      doc.querySelector(".text-wrapper-div");

    let description = cleanText(descEl ? descEl.innerText || descEl.textContent : "");
    if (!description) {
      const metaDesc = doc.querySelector('meta[name="description"]');
      description = cleanText(metaDesc ? metaDesc.getAttribute("content") : "");
    }

    const skillNodes = Array.from(
      doc.querySelectorAll(
        '.skills__item, a[href*="/projects?skills="], .project-skills a, .tag'
      )
    );
    const skills = Array.from(
      new Set(skillNodes.map((el) => cleanText(el.textContent)).filter(Boolean))
    ).slice(0, 15);

    let budget = baseItem.budget || "";
    let offersCount = baseItem.offers_count || "";
    let hireRate = "";

    const metaRows = Array.from(doc.querySelectorAll(".meta-row, table tr, .card-body tr"));
    for (const row of metaRows) {
      const rowText = cleanText(row.textContent);
      if (!rowText) continue;

      const cells = row.querySelectorAll("td, .meta-value, div");
      const valueText =
        cells.length >= 2 ? cleanText(cells[cells.length - 1].textContent) : "";

      if (!budget && rowText.includes("الميزانية")) {
        budget = valueText || rowText.replace("الميزانية", "").trim();
      } else if (rowText.includes("عدد العروض")) {
        offersCount = valueText || rowText.replace("عدد العروض", "").trim();
      } else if (!hireRate && rowText.includes("معدل التوظيف")) {
        hireRate = valueText || rowText.replace("معدل التوظيف", "").trim();
      }
    }

    if (!budget) {
      const budgetEl = doc.querySelector('[data-type="project-budget"]');
      if (budgetEl) budget = cleanText(budgetEl.textContent);
    }

    return {
      ...baseItem,
      description: description || baseItem.snippet || "",
      skills,
      budget,
      offers_count: offersCount,
      hire_rate: hireRate,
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
          enriched.push({ ...item, description: item.snippet || "", skills: [], hire_rate: "" });
          continue;
        }
        const html = await resp.text();
        const doc = new DOMParser().parseFromString(html, "text/html");
        if (detectBlock(doc)) {
          return {
            blocked: true,
            reason: "ظهر تحقق Cloudflare أثناء قراءة تفاصيل المشروع على مستقل.",
            items: enriched,
          };
        }
        enriched.push(extractDetailFromDoc(doc, item));
      } catch (_err) {
        enriched.push({ ...item, description: item.snippet || "", skills: [], hire_rate: "" });
      }
    }
    return { blocked: false, reason: "", items: enriched };
  }

  window.__RADAR_MOSTAQL__ = {
    extractListings,
    fetchDetails,
  };
})();
