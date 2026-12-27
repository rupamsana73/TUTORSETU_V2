
(function () {
    var labels = JSON.parse(document.getElementById("chart-labels").textContent);
    var users = JSON.parse(document.getElementById("chart-users").textContent);
    var enquiries = JSON.parse(document.getElementById("chart-enquiries").textContent);
    if (window.Chart) {
        new Chart(document.getElementById("users-chart"), {
            type: "line",
            data: { labels: labels, datasets: [{ label: "New users", data: users, borderColor: "#4f46e5", backgroundColor: "rgba(79,70,229,.12)", fill: true, tension: .35 }] },
            options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
        });
        new Chart(document.getElementById("enquiries-chart"), {
            type: "bar",
            data: { labels: labels, datasets: [{ label: "Enquiries", data: enquiries, backgroundColor: "#f59e0b" }] },
            options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
        });
    }
})();
