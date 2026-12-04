const viewer = document.getElementById("viewer");
const image = document.getElementById("image");
const overlay = document.getElementById("overlay");
const loupe = document.getElementById("loupe");
const magnifier = document.getElementById("magnifier");
const coordinateReadout = document.getElementById("coordinate-readout");
const zoom = 4;
const componentInstanceId = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
let componentArgs = {};
let overlayMarkers = [];
let overlayRevision = null;
let lastPointerPosition = null;
let dragOffset = null;

function sendMessage(type, data = {}) {
  window.parent.postMessage(
    { isStreamlitMessage: true, type, ...data },
    "*",
  );
}

function setFrameHeight() {
  sendMessage("streamlit:setFrameHeight", {
    height: Math.ceil(viewer.getBoundingClientRect().height),
  });
}

function drawOverlay() {
  if (!image.complete || !image.naturalWidth) {
    return;
  }

  const rect = image.getBoundingClientRect();
  const pixelRatio = window.devicePixelRatio || 1;
  overlay.width = Math.round(rect.width * pixelRatio);
  overlay.height = Math.round(rect.height * pixelRatio);
  const context = overlay.getContext("2d");
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  const radius = Math.max(4, Math.min(rect.width, rect.height) / 120);

  for (const marker of overlayMarkers) {
    const [xFraction, yFraction] = marker.position;
    const x = xFraction * rect.width;
    const y = yFraction * rect.height;
    context.beginPath();
    context.arc(x, y, radius, 0, 2 * Math.PI);
    context.fillStyle = marker.color;
    context.fill();
    context.lineWidth = 2;
    context.strokeStyle = "white";
    context.stroke();
    context.font = "12px sans-serif";
    context.lineWidth = 3;
    context.strokeStyle = "white";
    context.strokeText(marker.label, x + radius + 2, y - radius);
    context.fillStyle = marker.color;
    context.fillText(marker.label, x + radius + 2, y - radius);
  }
}

function addOptimisticMarker(event, rect) {
  const activeMarker = componentArgs.active_marker;
  if (!activeMarker) {
    return;
  }

  overlayMarkers.push({
    position: [
      (event.clientX - rect.left) / rect.width,
      (event.clientY - rect.top) / rect.height,
    ],
    color: activeMarker.color,
    label: activeMarker.label,
  });
  const nextPointNumber = Number.parseInt(activeMarker.label, 10) + 1;
  componentArgs.active_marker = {
    ...activeMarker,
    label: String(nextPointNumber),
  };
  drawOverlay();
}

function updateMagnifier(event) {
  if (!image.complete || !image.naturalWidth) {
    return;
  }

  lastPointerPosition = { clientX: event.clientX, clientY: event.clientY };
  const rect = image.getBoundingClientRect();
  const width = magnifier.clientWidth;
  const height = magnifier.clientHeight;
  const halfSourceWidth = width / zoom / 2;
  const halfSourceHeight = height / zoom / 2;
  const x = Math.min(
    Math.max(event.clientX - rect.left, Math.min(halfSourceWidth, rect.width / 2)),
    Math.max(rect.width - halfSourceWidth, rect.width / 2),
  );
  const y = Math.min(
    Math.max(event.clientY - rect.top, Math.min(halfSourceHeight, rect.height / 2)),
    Math.max(rect.height - halfSourceHeight, rect.height / 2),
  );

  magnifier.style.backgroundSize = `${rect.width * zoom}px ${rect.height * zoom}px`;
  magnifier.style.backgroundPosition =
    `${width / 2 - x * zoom}px ${height / 2 - y * zoom}px`;
  loupe.style.display = "block";
  keepLoupeInBounds();
  coordinateReadout.style.display = "block";
  updateCoordinateReadout(event, rect);
}

function updateCoordinateReadout(event, rect) {
  const calibration = componentArgs.calibration;
  if (!calibration) {
    coordinateReadout.textContent = "Calibrate the axes to see X/Y values";
    return;
  }

  const xFraction = (event.clientX - rect.left) / rect.width;
  const yFraction = (event.clientY - rect.top) / rect.height;
  const [originX, originY] = calibration.origin;
  const [xReferenceX, xReferenceY] = calibration.x_reference;
  const [yReferenceX, yReferenceY] = calibration.y_reference;
  const transform = (value, scale) =>
    scale === "Logarithmic" ? Math.log10(value) : value;
  const inverse = (value, scale) =>
    scale === "Logarithmic" ? 10 ** value : value;
  const originXValue = transform(calibration.origin_x, calibration.x_scale);
  const originYValue = transform(calibration.origin_y, calibration.y_scale);
  const xSpan =
    transform(calibration.x_value, calibration.x_scale) - originXValue;
  const ySpan =
    transform(calibration.y_value, calibration.y_scale) - originYValue;
  if (xSpan === 0 || ySpan === 0) {
    coordinateReadout.textContent = "Reference coordinates must differ from origin";
    return;
  }
  const xAxisX = (xReferenceX - originX) / xSpan;
  const xAxisY = (xReferenceY - originY) / xSpan;
  const yAxisX = (yReferenceX - originX) / ySpan;
  const yAxisY = (yReferenceY - originY) / ySpan;
  const pixelDeterminant =
    (xReferenceX - originX) * (yReferenceY - originY) -
    (yReferenceX - originX) * (xReferenceY - originY);
  if (Math.abs(pixelDeterminant) <= 1e-12) {
    coordinateReadout.textContent = "Calibration points must not be collinear";
    return;
  }
  const determinant = xAxisX * yAxisY - yAxisX * xAxisY;
  if (!Number.isFinite(determinant) || determinant === 0) {
    coordinateReadout.textContent = "Calibration is invalid";
    return;
  }

  const xDelta = xFraction - originX;
  const yDelta = yFraction - originY;
  const xValue = inverse(
    originXValue + (xDelta * yAxisY - yDelta * yAxisX) / determinant,
    calibration.x_scale,
  );
  const yValue = inverse(
    originYValue + (xAxisX * yDelta - xAxisY * xDelta) / determinant,
    calibration.y_scale,
  );
  const format = (value) =>
    new Intl.NumberFormat(undefined, { maximumSignificantDigits: 6 }).format(value);
  coordinateReadout.textContent = `X: ${format(xValue)}   Y: ${format(yValue)}`;
}

image.addEventListener("mousemove", updateMagnifier);
image.addEventListener("mouseenter", updateMagnifier);
viewer.addEventListener("mouseleave", () => {
  if (!dragOffset) {
    loupe.style.display = "none";
  }
});
image.addEventListener("click", (event) => {
  const rect = image.getBoundingClientRect();
  addOptimisticMarker(event, rect);
  sendMessage("streamlit:setComponentValue", {
    value: {
      x: event.clientX - rect.left,
      y: event.clientY - rect.top,
      width: rect.width,
      height: rect.height,
      unix_time: Date.now(),
      component_instance_id: componentInstanceId,
    },
  });
});

function keepLoupeInBounds() {
  const maxLeft = Math.max(0, viewer.clientWidth - loupe.offsetWidth);
  const maxTop = Math.max(0, viewer.clientHeight - loupe.offsetHeight);
  const parsedLeft = Number.parseFloat(loupe.style.left);
  const parsedTop = Number.parseFloat(loupe.style.top);
  const left = Number.isFinite(parsedLeft) ? parsedLeft : 16;
  const top = Number.isFinite(parsedTop) ? parsedTop : 16;
  loupe.style.left = `${Math.min(left, maxLeft)}px`;
  loupe.style.top = `${Math.min(top, maxTop)}px`;
}

loupe.addEventListener("pointerdown", (event) => {
  if (event.button !== 0) {
    return;
  }
  const rect = loupe.getBoundingClientRect();
  dragOffset = { x: event.clientX - rect.left, y: event.clientY - rect.top };
  loupe.classList.add("dragging");
  loupe.setPointerCapture(event.pointerId);
  event.preventDefault();
});

loupe.addEventListener("pointermove", (event) => {
  if (!dragOffset) {
    return;
  }
  const rect = viewer.getBoundingClientRect();
  const maxLeft = Math.max(0, viewer.clientWidth - loupe.offsetWidth);
  const maxTop = Math.max(0, viewer.clientHeight - loupe.offsetHeight);
  const left = event.clientX - rect.left - dragOffset.x;
  const top = event.clientY - rect.top - dragOffset.y;
  loupe.style.left = `${Math.max(0, Math.min(left, maxLeft))}px`;
  loupe.style.top = `${Math.max(0, Math.min(top, maxTop))}px`;
});

function stopDragging() {
  dragOffset = null;
  loupe.classList.remove("dragging");
}

loupe.addEventListener("pointerup", stopDragging);
loupe.addEventListener("pointercancel", stopDragging);
image.addEventListener("load", () => {
  setFrameHeight();
  drawOverlay();
  sendMessage("streamlit:setComponentValue", {
    value: {
      component_instance_id: componentInstanceId,
      image_loaded: true,
    },
  });
  if (lastPointerPosition) {
    updateMagnifier(lastPointerPosition);
  }
});
new ResizeObserver(() => {
  setFrameHeight();
  keepLoupeInBounds();
  drawOverlay();
}).observe(viewer);

window.addEventListener("message", (event) => {
  if (event.data?.type !== "streamlit:render") {
    return;
  }

  const source = event.data.args.src;
  componentArgs = event.data.args;
  let overlayChanged = false;
  if (overlayRevision !== componentArgs.overlay_revision) {
    overlayRevision = componentArgs.overlay_revision;
    overlayMarkers = componentArgs.markers ?? [];
    overlayChanged = true;
  }
  if (source && image.getAttribute("src") !== source) {
    image.src = source;
    magnifier.style.backgroundImage = `url("${source}")`;
  } else if (overlayChanged) {
    drawOverlay();
  }
  if (lastPointerPosition) {
    updateCoordinateReadout(lastPointerPosition, image.getBoundingClientRect());
  }
});

sendMessage("streamlit:componentReady", { apiVersion: 1 });
sendMessage("streamlit:setComponentValue", {
  value: {
    component_instance_id: componentInstanceId,
    request_image: true,
  },
});
