/*
This file was adapted from https://github.com/uber/deck.gl/ (MIT license).
*/

let lastPickedObject
let lastTooltip

const DEFAULT_STYLE = {
  fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif',
  display: "flex",
  flex: "wrap",
  maxWidth: "500px",
  flexDirection: "column",
  zIndex: 2,
}

function isPlainObject(v) {
  return v != null && typeof v === "object" && !Array.isArray(v) && Object.getPrototypeOf(v) === Object.prototype
}

function getDiv() {
  return document.createElement("div")
}

export function getTooltipDefault(pickedInfo) {
  if (!pickedInfo.picked) {
    return null
  }
  if (pickedInfo.object === lastPickedObject) {
    return lastTooltip
  }
  const tooltip = {
    html: tabularize(pickedInfo.object),
    style: DEFAULT_STYLE,
  }
  lastTooltip = tooltip
  lastPickedObject = pickedInfo.object
  return tooltip
}

const EXCLUDES = new Set(["position", "index"])

export function tabularize(json) {
  const dataTable = getDiv()

  for (const key in json) {
    if (EXCLUDES.has(key)) {
      continue
    }
    const header = getDiv()
    header.className = "header"
    header.textContent = key

    const valueElement = getDiv()
    valueElement.className = "value"
    valueElement.textContent = toText(json[key])

    const row = getDiv()
    setStyles(row, header, valueElement)
    row.appendChild(header)
    row.appendChild(valueElement)
    dataTable.appendChild(row)
  }

  return dataTable.innerHTML
}

function setStyles(row, header, value) {
  Object.assign(header.style, {
    fontWeight: 700,
    marginRight: "10px",
    flex: "1 1 0%",
  })

  Object.assign(value.style, {
    flex: "none",
    maxWidth: "250px",
    overflow: "hidden",
    whiteSpace: "nowrap",
    textOverflow: "ellipsis",
  })

  Object.assign(row.style, {
    display: "flex",
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "stretch",
  })
}

export function toText(jsonValue) {
  let text
  if (Array.isArray(jsonValue) && jsonValue.length > 4) {
    text = `Array<${jsonValue.length}>`
  } else if (typeof jsonValue === "string") {
    text = jsonValue
  } else if (typeof jsonValue === "number") {
    text = String(jsonValue)
  } else {
    try {
      text = JSON.stringify(jsonValue)
    } catch {
      text = "<Non-Serializable Object>"
    }
  }
  const MAX_LENGTH = 50
  if (text.length > MAX_LENGTH) {
    text = text.slice(0, MAX_LENGTH)
  }
  return text
}

export function substituteIn(template, json) {
  let output = template
  for (const key in json) {
    if (isPlainObject(json[key])) {
      for (const subkey in json[key]) {
        output = output.replace(`{${key}.${subkey}}`, json[key][subkey])
      }
    }
    output = output.replace(`{${key}}`, json[key])
  }
  return output
}

export function makeTooltip(tooltips, layers) {
  if (!tooltips) {
    return null
  }

  let perLayer = false
  const layerTooltips = {}
  for (let i = 0; i < (layers || []).length; i++) {
    const layer = layers[i]
    const layerId = layer?.id
    if (typeof tooltips !== "boolean" && (i.toString() in tooltips || layerId in tooltips)) {
      layerTooltips[layerId] = layerId in tooltips ? tooltips[layerId] : tooltips[i.toString()]
      perLayer = true
    }
  }

  if (tooltips.html || tooltips.text || perLayer) {
    return (pickedInfo) => {
      if (!pickedInfo.picked) {
        return null
      }

      const tooltip = perLayer ? layerTooltips[pickedInfo.layer.id] : tooltips
      if (tooltip == null) {
        return null
      } else if (typeof tooltip === "boolean") {
        return tooltip ? getTooltipDefault(pickedInfo) : null
      }

      const formattedTooltip = {
        style: tooltip.style || DEFAULT_STYLE,
      }

      if (tooltip.html) {
        formattedTooltip.html = substituteIn(tooltip.html, pickedInfo.object)
      } else {
        formattedTooltip.text = substituteIn(tooltip.text, pickedInfo.object)
      }

      return formattedTooltip
    }
  }

  return getTooltipDefault
}
