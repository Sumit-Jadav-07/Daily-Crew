"use strict";

/*
 * Daily Brew order support page.
 *
 * No framework: three fetch calls fill three containers. Everything from the
 * CSVs is written with textContent, never innerHTML, so a customer message
 * containing markup is displayed as text instead of being executed.
 */

const $ = (selector, root = document) => root.querySelector(selector);

/** Tiny element builder: h("div", { class: "x", text: "hi" }, child, "text") */
function h(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
        if (value === null || value === undefined || value === false) {
            continue;
        }
        if (key === "class") {
            node.className = value;
        } else if (key === "text") {
            node.textContent = value;
        } else if (key === "dataset") {
            Object.assign(node.dataset, value);
        } else {
            node.setAttribute(key, value);
        }
    }
    for (const child of children.flat()) {
        if (child === null || child === undefined || child === false) {
            continue;
        }
        node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
}

async function getJson(url) {
    const response = await fetch(url, { headers: { Accept: "application/json" } });
    if (!response.ok) {
        throw new Error(`${response.status} ${response.statusText}`);
    }
    return response.json();
}

function fmtDate(iso) {
    // The API sends "2026-11-20T10:12:00" with no zone, so it is parsed as
    // local wall-clock time and displayed unchanged.
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) {
        return iso;
    }
    return date.toLocaleString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false
    });
}

function money(amount) {
    return "\u20B9" + Number(amount).toLocaleString("en-IN");
}

function statusPill(status) {
    const safe = String(status || "").replace(/[^a-z]/g, "");
    return h("span", { class: `pill pill-${safe}`, text: status });
}

function orderBlock(order) {
    const tracking = order.awb
        ? `${order.courier || "Courier"} \u00B7 ${order.awb}`
        : "No courier / AWB yet";

    return h("div", { class: "order" },
        h("div", { class: "order-top" },
            statusPill(order.status),
            h("strong", { text: order.orderId }),
            h("span", { class: "muted", text: fmtDate(order.createdAt) })
        ),
        h("div", { class: "order-meta" },
            h("span", { text: tracking }),
            h("span", { text: order.items }),
            h("span", { text: money(order.total) })
        )
    );
}

/* ---------------- search ---------------- */

const searchInput = $("#q");
const searchResult = $("#search-result");

async function runSearch(raw) {
    const query = String(raw || "").trim();
    if (!query) {
        searchInput.focus();
        return;
    }
    searchInput.value = query;
    searchResult.replaceChildren(h("p", { class: "empty", text: "Searching\u2026" }));

    try {
        const data = await getJson(`/api/search?q=${encodeURIComponent(query)}`);
        renderSearch(data);
    } catch (error) {
        searchResult.replaceChildren(
            h("p", { class: "error", text: `Search failed: ${error.message}` })
        );
    }
}

function renderSearch(data) {
    if (!data.matchedBy || data.matchedBy === "NONE") {
        searchResult.replaceChildren(
            h("p", { class: "empty" },
                `No customer found for \u201C${data.query}\u201D. `,
                "Check the number, or try the order ID or AWB exactly as it appears on the label."
            )
        );
        return;
    }

    const rows = data.orders.map((order) => h("tr", {},
        h("td", {}, h("strong", { text: order.orderId })),
        h("td", {}, statusPill(order.status)),
        h("td", { text: fmtDate(order.createdAt) }),
        h("td", { text: order.awb ? `${order.courier} \u00B7 ${order.awb}` : "\u2014" }),
        h("td", { text: order.items }),
        h("td", { class: "num", text: money(order.total) })
    ));

    const count = data.orders.length;
    searchResult.replaceChildren(
        h("div", { class: "result-head" },
            h("div", {},
                h("h3", { text: data.customerName || "Customer" }),
                h("span", { class: "muted", text: data.customerPhone || "" })
            ),
            h("span", {
                class: "pill pill-muted",
                text: `matched by ${data.matchedBy.toLowerCase().replace("_", " ")}`
            })
        ),
        h("p", { class: "hint", text: `${count} order${count === 1 ? "" : "s"}, newest first` }),
        h("div", { class: "table-wrap" },
            h("table", {},
                h("thead", {}, h("tr", {},
                    h("th", { text: "Order" }),
                    h("th", { text: "Status" }),
                    h("th", { text: "Placed" }),
                    h("th", { text: "Courier / AWB" }),
                    h("th", { text: "Items" }),
                    h("th", { class: "num", text: "Total" })
                )),
                h("tbody", {}, rows)
            )
        )
    );
}

function searchAndScroll(query) {
    runSearch(query);
    $(".search").scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ---------------- flags ---------------- */

const lateList = $("#late-list");
const multiList = $("#multi-list");

async function loadFlags() {
    let data;
    try {
        data = await getJson("/api/flags");
    } catch (error) {
        lateList.replaceChildren(h("p", { class: "error", text: `Could not load flags: ${error.message}` }));
        return;
    }

    $("#late-count").textContent = data.lateShipments.length;
    $("#multi-count").textContent = data.multiTicketCustomers.length;
    $("#late-note").replaceChildren(
        "Orders still marked ",
        h("em", { text: "shipped" }),
        ` more than ${data.staleShipmentDays} days after they were created.`
    );

    if (data.lateShipments.length === 0) {
        lateList.replaceChildren(h("p", { class: "empty", text: "Nothing is late. " }));
    } else {
        lateList.replaceChildren(...data.lateShipments.map(lateRow));
    }

    if (data.multiTicketCustomers.length === 0) {
        multiList.replaceChildren(h("p", { class: "empty", text: "No customer has more than one open ticket." }));
    } else {
        multiList.replaceChildren(...data.multiTicketCustomers.map(multiRow));
    }
}

function lateRow(flagged) {
    const order = flagged.order;
    const row = h("button", { class: "row", type: "button" },
        h("div", { class: "row-main" },
            h("strong", { text: order.orderId }),
            statusPill(order.status),
            h("span", { class: "badge badge-red", text: `${flagged.daysSinceCreated} days` })
        ),
        h("div", { class: "row-sub", text: `${order.customerName} \u00B7 ${order.customerPhone}` }),
        h("div", {
            class: "row-meta",
            text: `${fmtDate(order.createdAt)} \u00B7 ${order.courier || "no courier"}`
                + (order.awb ? ` \u00B7 ${order.awb}` : "")
        })
    );
    row.addEventListener("click", () => searchAndScroll(order.orderId));
    return row;
}

function multiRow(customer) {
    const row = h("button", { class: "row", type: "button" },
        h("div", { class: "row-main" },
            h("strong", { text: customer.customerName || customer.customerPhone }),
            h("span", { class: "badge badge-red", text: `${customer.openTickets} open` })
        ),
        h("div", { class: "row-sub", text: customer.customerPhone })
    );
    row.addEventListener("click", () => searchAndScroll(customer.customerPhone));
    return row;
}

/* ---------------- open tickets ---------------- */

const ticketList = $("#ticket-list");

async function loadTickets() {
    let queue;
    try {
        queue = await getJson("/api/tickets/open");
    } catch (error) {
        ticketList.replaceChildren(
            h("p", { class: "error", text: `Could not load tickets: ${error.message}` })
        );
        return;
    }

    $("#ticket-count").textContent = queue.length;

    if (queue.length === 0) {
        ticketList.replaceChildren(h("p", { class: "empty", text: "No open tickets." }));
        return;
    }
    ticketList.replaceChildren(...queue.map(ticketCard));
}

function ticketCard(view) {
    const ticket = view.ticket;
    const replyId = `reply-${ticket.ticketId}`;

    const textarea = h("textarea", { id: replyId, class: "reply", rows: 5, spellcheck: "true" });
    textarea.value = view.suggestedReply;

    const copyStatus = h("span", { class: "copy-status", "aria-live": "polite" });
    const copyButton = h("button", { class: "btn-ghost", type: "button", text: "Copy reply" });
    let timer;
    copyButton.addEventListener("click", async () => {
        const ok = await copyToClipboard(textarea.value);
        copyStatus.textContent = ok ? "Copied" : "Select the text and press Ctrl+C";
        clearTimeout(timer);
        timer = setTimeout(() => {
            copyStatus.textContent = "";
        }, 1800);
    });

    const customer = h("button", {
        class: "link",
        type: "button",
        text: `${view.latestOrder?.customerName || "Unknown customer"} \u00B7 ${ticket.customerPhone}`
    });
    customer.addEventListener("click", () => searchAndScroll(ticket.customerPhone));

    return h("article", { class: view.late ? "ticket ticket-late" : "ticket" },
        h("div", { class: "ticket-head" },
            h("div", { class: "ticket-title" },
                h("span", { class: "ticket-id", text: ticket.ticketId }),
                h("span", { class: "pill pill-muted", text: ticket.channel }),
                h("span", { class: "muted", text: fmtDate(ticket.createdAt) })
            ),
            view.late
                ? h("span", {
                    class: "badge badge-red",
                    text: `Shipped ${view.daysSinceCreated} days ago`
                })
                : null
        ),
        h("p", { class: "ticket-msg", text: ticket.message }),
        h("div", { class: "ticket-customer" }, customer),
        view.latestOrder
            ? orderBlock(view.latestOrder)
            : h("p", { class: "empty", text: "No order found for this phone number." }),
        h("label", { class: "reply-label", for: replyId, text: "Suggested reply" }),
        textarea,
        h("div", { class: "reply-actions" }, copyButton, copyStatus)
    );
}

async function copyToClipboard(value) {
    if (navigator.clipboard && window.isSecureContext) {
        try {
            await navigator.clipboard.writeText(value);
            return true;
        } catch {
            // fall through to the old path
        }
    }
    const area = document.createElement("textarea");
    area.value = value;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    let ok = false;
    try {
        ok = document.execCommand("copy");
    } catch {
        ok = false;
    }
    area.remove();
    return ok;
}

/* ---------------- start ---------------- */

$("#search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    runSearch(searchInput.value);
});

loadTickets();
loadFlags();
