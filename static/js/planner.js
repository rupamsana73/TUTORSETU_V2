(() => {
    const panel = document.querySelector('.planner');
    if (!panel) return;
    const find = id => document.getElementById(id);
    const money = new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR', maximumFractionDigits:0});
    const rate = find('rate'), hours = find('hours');
    const avatar = find('initial'), icon = avatar.firstElementChild;
    for (const key of ['name', 'subject', 'area']) {
        const field = find('draft-' + key), display = find('display-' + key);
        const fallback = display.textContent;
        const update = () => {
            const value = field.value.trim();
            display.textContent = value || fallback;
            if (key === 'name') avatar.replaceChildren(value ? Array.from(value)[0].toUpperCase() : icon);
        };
        field.addEventListener('input', update);
        update();
    }
    function calculate() {
        find('fee').textContent = money.format(rate.valueAsNumber);
        find('time').textContent = hours.value + (hours.value === '1' ? ' hr' : ' hrs');
        find('total').textContent = money.format(rate.valueAsNumber * hours.valueAsNumber * 4);
        for (const slider of [rate, hours]) {
            slider.style.setProperty('--level', 100 * (slider.valueAsNumber - slider.min) / (slider.max - slider.min) + '%');
        }
    }
    rate.addEventListener('input', calculate);
    hours.addEventListener('input', calculate);
    calculate();
    panel.hidden = false;
})();
