// Draws the two charts from figures the server already calculated.
const data = JSON.parse(document.getElementById("data").textContent);
new Chart(document.getElementById("cat"), {type: "doughnut", data: {labels: Object.keys(data.categories),
  datasets: [{data: Object.values(data.categories).map(p => p / 100),
    backgroundColor: ["#B85C55", "#4f83a8", "#D5A34A", "#8a6d9e", "#64866F", "#8b8f94"]}]}});
const days = Object.keys(data.daily).sort();
new Chart(document.getElementById("day"), {type: "bar", data: {labels: days,
  datasets: [{label: "Spent", data: days.map(d => data.daily[d]), backgroundColor: "#64866F"}]}});
