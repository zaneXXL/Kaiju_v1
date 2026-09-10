function escapeMap(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function escapeHtml(value) {
  return escapeMap(value);
}

export function labelizeKey(key) {
  if (!key) return "Settings";
  return String(key)
    .replaceAll("_", " ")
    .split(" ")
    .filter(Boolean)
    .map((segment) => (segment.length <= 3 ? segment.toUpperCase() : `${segment[0].toUpperCase()}${segment.slice(1)}`))
    .join(" ");
}

export function getValueAtPath(source, path) {
  if (!path) return source;
  return String(path)
    .split(".")
    .filter(Boolean)
    .reduce((cursor, segment) => (cursor && typeof cursor === "object" ? cursor[segment] : undefined), source);
}

export function topLevelSectionKeys(schema) {
  return (schema?.children ?? []).map((node) => node.key);
}

export function findSchemaNode(schema, path) {
  if (!schema) return null;
  const parts = String(path).split(".").filter(Boolean);
  let current = schema;
  for (const part of parts) {
    current = (current?.children ?? []).find((child) => child.key === part);
    if (!current) return null;
  }
  return current;
}

function jsonValue(value) {
  return escapeHtml(JSON.stringify(value ?? null, null, 2));
}

function renderHint(node) {
  return node?.description ? `<p class="settings-field-hint">${escapeHtml(node.description)}</p>` : "";
}

function renderLeafField(node, value) {
  const kind = node.kind;
  const path = escapeHtml(node.path);
  if (node.editor === "select" && Array.isArray(node.options) && node.options.length) {
    return `
      <label class="settings-field">
        <span class="settings-field-label">${escapeHtml(node.label)}</span>
        ${renderHint(node)}
        <select data-config-path="${path}" data-field-kind="${escapeHtml(kind)}">
          ${node.options
            .map((option) => {
              const selected = String(value ?? "") === String(option.value) ? "selected" : "";
              return `<option value="${escapeHtml(option.value)}" ${selected}>${escapeHtml(option.label ?? option.value)}</option>`;
            })
            .join("")}
        </select>
      </label>
    `;
  }

  if (kind === "boolean") {
    return `
      <label class="settings-toggle-field">
        <span class="settings-toggle-copy">
          <strong>${escapeHtml(node.label)}</strong>
          ${renderHint(node)}
        </span>
        <span class="settings-toggle-control">
          <input type="checkbox" data-config-path="${path}" data-field-kind="boolean" ${value ? "checked" : ""} />
          <span>${value ? "On" : "Off"}</span>
        </span>
      </label>
    `;
  }

  if (kind === "integer" || kind === "number") {
    return `
      <label class="settings-field">
        <span class="settings-field-label">${escapeHtml(node.label)}</span>
        ${renderHint(node)}
        <input
          type="number"
          inputmode="decimal"
          step="${kind === "integer" ? "1" : "any"}"
          value="${escapeHtml(value ?? "")}"
          data-config-path="${path}"
          data-field-kind="${escapeHtml(kind)}"
        />
      </label>
    `;
  }

  if (kind === "array" || kind === "null" || node.editor === "json") {
    return `
      <label class="settings-field settings-field--json">
        <span class="settings-field-label">${escapeHtml(node.label)}</span>
        ${renderHint(node)}
        <textarea rows="6" data-config-path="${path}" data-field-kind="${escapeHtml(kind === "null" ? "json" : kind)}">${jsonValue(value)}</textarea>
      </label>
    `;
  }

  return `
    <label class="settings-field">
      <span class="settings-field-label">${escapeHtml(node.label)}</span>
      ${renderHint(node)}
      <input
        type="text"
        value="${escapeHtml(value ?? "")}"
        data-config-path="${path}"
        data-field-kind="string"
      />
    </label>
  `;
}

export function renderNode(node, value, depth = 0) {
  if (!node) return "";
  if (node.kind === "object" && Array.isArray(node.children) && node.children.length && node.editor !== "json") {
    const nestedClass = depth === 0 ? "settings-node-card" : "settings-subgroup";
    const nestedTitle = depth === 0 ? "h3" : "h4";
    return `
      <section class="${nestedClass}">
        <header class="settings-node-head">
          <${nestedTitle}>${escapeHtml(node.label)}</${nestedTitle}>
          ${node.description ? `<p>${escapeHtml(node.description)}</p>` : ""}
        </header>
        <div class="settings-node-grid">
          ${node.children.map((child) => renderNode(child, value?.[child.key], depth + 1)).join("")}
        </div>
      </section>
    `;
  }
  return renderLeafField(node, value);
}

export function renderSectionGroups(schema, config, groups = []) {
  return groups
    .map((group) => {
      const renderedNodes = (group.keys ?? [])
        .map((key) => findSchemaNode(schema, key))
        .filter(Boolean)
        .map((node) => renderNode(node, getValueAtPath(config, node.path), 0))
        .join("");

      if (!renderedNodes) return "";

      return `
        <section class="settings-group">
          <header class="settings-group-head">
            <div>
              <p class="panel-eyebrow">${escapeHtml(group.eyebrow ?? "Config Group")}</p>
              <h2>${escapeHtml(group.title ?? "Settings Group")}</h2>
            </div>
            ${group.description ? `<p>${escapeHtml(group.description)}</p>` : ""}
          </header>
          <div class="settings-group-body">
            ${renderedNodes}
          </div>
        </section>
      `;
    })
    .join("");
}
