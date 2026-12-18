export function calculateTotal(lines) {
  return lines.reduce((total, line) => total + (line.quantity * line.currentPrice), 0);
}
