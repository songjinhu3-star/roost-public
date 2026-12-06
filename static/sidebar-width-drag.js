// A crossing locks this gesture. A fresh grab at the stop can move either way.
window.sidebarWidthAtPointer = function(startX, startWidth, stopWidth) {
  let width = startWidth;
  let locked = false;
  return x => {
    if (locked) return stopWidth;
    const next = startWidth + (x - startX);
    locked = (width < stopWidth && next >= stopWidth) ||
             (width > stopWidth && next <= stopWidth);
    width = locked ? stopWidth : next;
    return width;
  };
};
