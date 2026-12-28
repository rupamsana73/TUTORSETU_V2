(() => {
    // Download the public catalog once, only when a visitor uses an area field.
    let catalog;
    const normalize = s => s.toLowerCase().replace(/\s+/g, '');
    document.querySelectorAll('input[data-catalog]').forEach((input, i) => {
        const district = input.form.elements.district;
        const hints = document.createElement('datalist');
        hints.id = 'area-hints-' + i;
        input.after(hints);
        input.setAttribute('list', hints.id);
        async function refresh() {
            try {
                catalog ??= fetch(input.dataset.catalog).then(r => r.json());
                const {areas} = await catalog;
                const query = normalize(input.value);
                const matches = areas.filter(([name, city, pin]) =>
                    (!district.value || district.value === city) &&
                    (normalize(name).includes(query) || pin.startsWith(query)));
                matches.sort(([a],[b]) => Number(normalize(b).startsWith(query)) - Number(normalize(a).startsWith(query)));
                hints.replaceChildren(...matches.slice(0, 40).map(([name, city, pin]) =>
                    new Option(city, name + ' · ' + pin)));
            } catch {
                catalog = null; // Text and PIN submission still works offline from the catalog.
            }
        }
        input.addEventListener('focus', refresh);
        input.addEventListener('input', refresh);
        district.addEventListener('change', () => { input.value = ''; refresh(); });
    });

    // Keep Django's original select and IDs, including any saved selections.
    document.querySelectorAll('select:is([name="city"],[name="preferred_location"],[name="location"],[name="teaching_areas"])').forEach(select => {
        const options = Array.from(select.options).filter(o => o.value);
        if (!options.some(o => / · \d{6}$/.test(o.text))) return;
        const records = options.map(o => ({
            o, text: normalize(o.text), district: o.text.split(', ').pop().split(' · ')[0]
        }));
        const district = document.createElement('select');
        district.className = 'form-select form-select-sm mb-2';
        district.setAttribute('aria-label', 'Filter areas by district');
        district.add(new Option('All districts', ''));
        new Set(records.map(r => r.district)).forEach(city => district.add(new Option(city, city)));
        const search = document.createElement('input');
        search.type = 'search';
        search.className = 'form-control form-control-sm mb-2';
        search.placeholder = 'Filter by area or PIN';
        search.setAttribute('aria-label', search.placeholder);
        const blank = new Option('Choose area', '');
        const info = document.createElement('small');
        info.className = 'd-block text-muted mt-1';
        info.setAttribute('aria-live', 'polite');
        select.before(district, search);
        select.after(info);
        const picker = select.multiple ? document.createElement('select') : select;
        if (select.multiple) {
            picker.className = 'form-select';
            picker.setAttribute('aria-label', 'Add a teaching area');
            select.before(picker);
            select.hidden = true;
            picker.addEventListener('change', () => {
                const record = records.find(r => r.o.value === picker.value);
                if (record) record.o.selected = true;
                search.value = '';
                filter();
            });
        }
        function filter() {
            const q = normalize(search.value);
            const shown = records.filter(r => (!district.value || r.district === district.value) && r.text.includes(q));
            if (select.multiple) {
                picker.replaceChildren(new Option('Add a teaching area', ''), ...shown
                    .filter(r => !r.o.selected).slice(0, 80).map(r => new Option(r.o.text, r.o.value)));
                info.replaceChildren(shown.length > 80 ? 'Type to narrow the first 80 results. ' : '');
                for (const o of select.selectedOptions) {
                    const remove = document.createElement('button');
                    remove.type = 'button';
                    remove.className = 'btn btn-sm btn-outline-secondary me-1 mb-1';
                    remove.textContent = o.text + ' ×';
                    remove.setAttribute('aria-label', 'Remove ' + o.text);
                    remove.onclick = () => { o.selected = false; filter(); };
                    info.append(remove);
                }
            } else {
                const old = select.value;
                const nodes = shown.map(r => r.o);
                if (old && !nodes.includes(select.selectedOptions[0])) nodes.unshift(select.selectedOptions[0]);
                select.replaceChildren(blank, ...nodes);
                select.value = old;
                info.textContent = shown.length + ' areas found';
            }
        }
        search.addEventListener('input', filter);
        district.addEventListener('change', filter);
        if (select.multiple) filter();
    });
})();
