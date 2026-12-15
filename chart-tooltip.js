(() => {
    const chart = document.getElementById("{plot_id}");
    let host = document;
    try {
        if (window.frameElement && window.parent.document.body) host = window.parent.document;
    } catch {
        // The same tooltip can remain inside a chart when the frame is isolated.
    }
    let tooltip = host.getElementById("pbi-chart-tooltip");
    if (!tooltip) {
        tooltip = host.createElement("div");
        tooltip.id = "pbi-chart-tooltip";
        tooltip.setAttribute("role", "tooltip");
        tooltip.hidden = true;
        tooltip.style.cssText = "position:fixed;z-index:2147483640;pointer-events:none;background:#fff;"
            + "color:#242424;border:1px solid #e3e3e3;box-shadow:0 2px 10px #0003;padding:13px 15px;"
            + "font:14px/1.45 'Segoe UI',Arial,sans-serif;max-width:calc(100vw - 16px)";
        host.body.append(tooltip);
    }

    const ownsTooltip = () => tooltip.dataset.chart === chart.id;
    const hide = () => {
        if (ownsTooltip()) tooltip.hidden = true;
    };
    const format = (value, kind) => {
        if (value == null) return "";
        if (!kind || typeof value !== "number") return String(value).replace(/<br\s*\/?\s*>/gi, " ");
        const digits = Number(kind[0]);
        return new Intl.NumberFormat("en-US", {minimumFractionDigits: digits, maximumFractionDigits: digits})
            .format(value) + (kind.endsWith("%") ? "%" : "");
    };
    if (host !== document && !tooltip.dataset.matrixReady) {
        tooltip.dataset.matrixReady = "true";
        host.addEventListener("pointerover", event => {
            const cell = event.target.closest?.("[data-pbi-tooltip]");
            if (!cell) return;
            const title = host.createElement("strong");
            title.textContent = cell.dataset.pbiTooltip;
            const value = host.createElement("div");
            value.textContent = cell.textContent;
            tooltip.replaceChildren(title, value);
            tooltip.dataset.chart = "matrix";
            tooltip.hidden = false;
            tooltip.style.left = Math.max(7, Math.min(event.clientX + 12,
                host.defaultView.innerWidth - tooltip.offsetWidth - 7)) + "px";
            tooltip.style.top = Math.max(7, event.clientY - tooltip.offsetHeight - 8) + "px";
        });
        host.addEventListener("pointerout", event => {
            if (tooltip.dataset.chart === "matrix" && event.target.closest?.("[data-pbi-tooltip]")) {
                tooltip.hidden = true;
            }
        });
    }
    const read = (point, key) => {
        if (typeof key === "number") return point.customdata?.[key];
        if (key === "series") return point.data.name;
        return point[key];
    };
    const move = (event) => {
        if (tooltip.hidden || !ownsTooltip() || !event) return;
        const bounds = host === document ? null : window.frameElement?.getBoundingClientRect();
        const x = bounds ? bounds.left + event.clientX * bounds.width / window.innerWidth : event.clientX;
        const y = bounds ? bounds.top + event.clientY * bounds.height / window.innerHeight : event.clientY;
        const viewport = host.defaultView;
        const width = tooltip.offsetWidth;
        const height = tooltip.offsetHeight;
        const left = x + width + 16 <= viewport.innerWidth ? x + 15 : x - width - 14;
        tooltip.style.left = Math.max(7, left) + "px";
        tooltip.style.top = Math.max(7, Math.min(y - 16, viewport.innerHeight - height - 7)) + "px";
    };
    chart.on("plotly_hover", ({points, event}) => {
        const items = points.filter(point => point.data.meta?.tooltip)
            .sort((a, b) => a.curveNumber - b.curveNumber);
        if (!items.length) return;
        const first = items[0];
        const spec = first.data.meta.tooltip;
        tooltip.replaceChildren();
        if (spec.heading != null) {
            const heading = host.createElement("strong");
            heading.textContent = format(read(first, spec.heading));
            heading.style.cssText = "display:block;font-size:15px;margin-bottom:2px";
            tooltip.append(heading);
        }
        const rows = host.createElement("div");
        rows.style.cssText = "display:grid;grid-template-columns:auto auto auto;column-gap:10px";
        const append = (point, [label, key, kind, marker]) => {
            const dot = host.createElement("span");
            if (marker) {
                const color = point.data.line?.color || point.data.marker?.color;
                dot.style.cssText = "width:9px;height:9px;border-radius:50%;margin:auto 4px auto 0";
                dot.style.backgroundColor = typeof color === "string" ? color : "#4F79B7";
            }
            const name = host.createElement("span");
            name.style.textAlign = "right";
            name.textContent = label === "$series" ? point.data.name : label;
            const value = host.createElement("span");
            value.style.whiteSpace = "nowrap";
            value.textContent = format(read(point, key), kind);
            rows.append(dot, name, value);
        };
        for (const point of items) {
            for (const row of point.data.meta.tooltip.rows) append(point, row);
        }
        for (const row of spec.extra || []) append(first, row);
        tooltip.append(rows);
        tooltip.dataset.chart = chart.id;
        tooltip.hidden = false;
        move(event);
    });
    chart.on("plotly_unhover", hide);
    chart.addEventListener("pointermove", move);
    chart.addEventListener("pointerleave", hide);
    window.addEventListener("pagehide", hide);
})();
