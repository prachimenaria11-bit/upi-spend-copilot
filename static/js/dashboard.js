// Draws the charts from figures the server already calculated.
const data = JSON.parse(document.getElementById("data").textContent);
Chart.defaults.color = getComputedStyle(document.documentElement).getPropertyValue("--ink");
const colours = {Food: "#b85c55", Travel: "#4f83a8", Shopping: "#d5a34a", Entertainment: "#8a6d9e", Bills: "#64866f", Other: "#8b8f94"};
const draw = (id, type, labels, datasets) => new Chart(document.getElementById(id),
  {type, data: {labels, datasets}, options: {maintainAspectRatio: false}});
const dates = Array.from({length: 31}, (_, i) => String(i + 1).padStart(2, "0"));
const running = (daily) => { let total = 0, last = Object.keys(daily).sort().pop() || "00";
  return dates.filter(d => d <= last).map(d => total += daily[d] || 0); };
const line = (label, values, c) => ({label, data: values, borderColor: c, backgroundColor: c, pointRadius: 0});
draw("line", "line", dates, [line("This month", running(data.daily), "#d5a34a"), line("Previous month", running(data.previous), "#8b8f94")]);
draw("cat", "doughnut", Object.keys(data.categories), [{data: Object.values(data.categories).map(p => p / 100),
  backgroundColor: Object.keys(data.categories).map(c => colours[c])}]);
const days = Object.keys(data.daily).sort();
draw("day", "bar", days, [{label: "Spent", data: days.map(d => data.daily[d]), backgroundColor: "#4f83a8"}]);
