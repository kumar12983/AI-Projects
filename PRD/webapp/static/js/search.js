// ============================================
// Search Page JavaScript
// ============================================

document.addEventListener('DOMContentLoaded', () => {
            function ensureLunaModal() {
                let modal = document.getElementById('luna-report-modal');
                if (modal) return modal;

                modal = document.createElement('div');
                modal.id = 'luna-report-modal';
                modal.className = 'luna-modal';
                modal.setAttribute('role', 'dialog');
                modal.setAttribute('aria-modal', 'true');
                modal.setAttribute('aria-label', 'Luna suburb report');
                modal.innerHTML = `
                    <div class="luna-modal-backdrop"></div>
                    <div class="luna-modal-panel">
                        <div class="luna-modal-header">
                            <div>
                                <span class="luna-eyebrow">AI Assisted Report</span>
                                <h2 id="luna-modal-title">Suburb overview</h2>
                            </div>
                            <button type="button" class="luna-modal-close" aria-label="Close report">&times;</button>
                        </div>
                        <div id="luna-report-content" class="luna-report-content"></div>
                    </div>
                `;
                document.body.appendChild(modal);

                modal.querySelector('.luna-modal-close').addEventListener('click', () => modal.remove());
                modal.querySelector('.luna-modal-backdrop').addEventListener('click', () => modal.remove());
                return modal;
            }

            async function askLuna(button) {
                const modal = ensureLunaModal();
                const title = modal.querySelector('#luna-modal-title');
                const content = modal.querySelector('#luna-report-content');
                title.textContent = `${button.dataset.suburb}, ${button.dataset.state} ${button.dataset.postcode}`;
                content.innerHTML = '<div class="luna-loading"><span class="luna-spinner"></span> Luna is preparing the suburb report...</div>';
                modal.classList.add('open');
                button.disabled = true;

                try {
                    const response = await fetch('/api/suburb/luna-report', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({
                            suburb: button.dataset.suburb,
                            postcode: button.dataset.postcode,
                            state: button.dataset.state
                        })
                    });
                    const data = await response.json();
                    if (!response.ok) throw new Error(data.error || 'Failed to generate report');
                    content.replaceChildren(renderLunaReport(data.report));
                } catch (error) {
                    content.innerHTML = `<div class="error">${error.message}</div>`;
                } finally {
                    button.disabled = false;
                }
            }

            function bindLunaButtons(root) {
                root.querySelectorAll('.luna-report-button').forEach(button => {
                    button.addEventListener('click', (event) => {
                        event.stopPropagation();
                        askLuna(button);
                    });
                });
            }

            function navigateToAddressLookup(suburb, postcode, state) {
                const params = new URLSearchParams();
                if (suburb) params.set('suburb', suburb);
                if (postcode) params.set('postcode', postcode);
                if (state) params.set('state', state);
                params.set('auto', 'true');
                window.location.assign(`/address-lookup?${params.toString()}`);
            }

            function bindSuburbRows(root) {
                root.querySelectorAll('tr[data-suburb]').forEach(row => {
                    row.classList.add('clickable-row');
                    row.addEventListener('click', (event) => {
                        if (event.target.closest('button, a')) return;
                        navigateToAddressLookup(
                            row.dataset.suburb,
                            row.dataset.postcode,
                            row.dataset.state
                        );
                    });
                });
            }

            function renderLunaReport(markdown) {
                const wrapper = document.createElement('div');
                wrapper.className = 'luna-report-text';

                const escapeHtml = (value) => value
                    .replace(/&/g, '&amp;')
                    .replace(/</g, '&lt;')
                    .replace(/>/g, '&gt;')
                    .replace(/"/g, '&quot;')
                    .replace(/'/g, '&#039;');

                const inlineMarkdown = (value) => {
                    let escaped = escapeHtml(value);
                    escaped = escaped.replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g,
                        '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
                    escaped = escaped.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
                    escaped = escaped.replace(/\*([^*]+)\*/g, '<em>$1</em>');
                    return escaped;
                };

                let list = null;
                let tableLines = [];
                let listType = '';

                const flushList = () => {
                    if (list) {
                        wrapper.appendChild(list);
                        list = null;
                        listType = '';
                    }
                };

                const parseTableRow = (line) => line
                    .split('|')
                    .map(cell => cell.trim())
                    .filter(cell => cell !== '');

                const isSeparatorRow = (line) =>
                    /^\|?[\s:-]+(\|[\s:-]+)+\|?$/.test(line.trim());

                const flushTable = () => {
                    if (tableLines.length < 2) {
                        tableLines = [];
                        return;
                    }
                    const rows = tableLines
                        .map(parseTableRow)
                        .filter(row => row.length > 0);
                    tableLines = [];
                    if (rows.length === 0) return;

                    const table = document.createElement('table');
                    table.className = 'luna-inline-table';

                    const headerRow = rows[0];
                    const thead = document.createElement('thead');
                    const headTr = document.createElement('tr');
                    headerRow.forEach(cell => {
                        const th = document.createElement('th');
                        th.innerHTML = inlineMarkdown(cell);
                        headTr.appendChild(th);
                    });
                    thead.appendChild(headTr);
                    table.appendChild(thead);

                    const tbody = document.createElement('tbody');
                    rows.slice(1).forEach(row => {
                        if (row.length === headerRow.length && row.every(cell => /^[-: ]+$/.test(cell))) return;
                        const tr = document.createElement('tr');
                        row.forEach(cell => {
                            const td = document.createElement('td');
                            td.innerHTML = inlineMarkdown(cell);
                            tr.appendChild(td);
                        });
                        tbody.appendChild(tr);
                    });
                    table.appendChild(tbody);
                    wrapper.appendChild(table);
                };

                for (const rawLine of markdown.split('\n')) {
                    const line = rawLine.trim();
                    if (!line) {
                        flushList();
                        flushTable();
                        continue;
                    }

                    if (line.includes('|')) {
                        const cells = parseTableRow(line);
                        if (cells.length >= 2 || isSeparatorRow(line)) {
                            flushList();
                            tableLines.push(line);
                            continue;
                        }
                    } else if (tableLines.length > 0) {
                        flushTable();
                    }

                    const markdownHeading = line.match(/^#{1,6}\s+(.+)$/);
                    if (markdownHeading) {
                        flushList();
                        flushTable();
                        const h3 = document.createElement('h3');
                        h3.innerHTML = inlineMarkdown(markdownHeading[1]);
                        wrapper.appendChild(h3);
                        continue;
                    }

                    const heading = line.match(/^\*\*(?:\d+\.\s*)?(.+)\*\*$/);
                    if (heading) {
                        flushList();
                        flushTable();
                        const h3 = document.createElement('h3');
                        h3.innerHTML = inlineMarkdown(heading[1]);
                        wrapper.appendChild(h3);
                        continue;
                    }

                    const unordered = line.match(/^[-*]\s+(.+)$/);
                    const ordered = line.match(/^\d+\.\s+(.+)$/);

                    if (unordered || ordered) {
                        const nextListType = ordered ? 'ol' : 'ul';
                        if (!list || listType !== nextListType) {
                            flushList();
                            list = document.createElement(nextListType);
                            listType = nextListType;
                        }
                        const li = document.createElement('li');
                        li.innerHTML = inlineMarkdown((unordered || ordered)[1]);
                        list.appendChild(li);
                        continue;
                    }

                    flushList();
                    flushTable();
                    const paragraph = document.createElement('p');
                    paragraph.innerHTML = inlineMarkdown(line);
                    wrapper.appendChild(paragraph);
                }
                flushList();
                flushTable();
                return wrapper;
            }

            // Tab switching
            const tabButtons = document.querySelectorAll('.tab-button');
            const tabContents = document.querySelectorAll('.tab-content');

            tabButtons.forEach(button => {
                button.addEventListener('click', () => {
                    const tabName = button.dataset.tab;

                    // Remove active class from all tabs
                    tabButtons.forEach(btn => btn.classList.remove('active'));
                    tabContents.forEach(content => content.classList.remove('active'));

                    // Add active class to clicked tab
                    button.classList.add('active');
                    document.getElementById(`${tabName}-tab`).classList.add('active');
                });
            });

            // ============================================
            // Search by Postcode
            // ============================================

            const postcodeInput = document.getElementById('postcode-input');
            const postcodeSearchBtn = document.getElementById('postcode-search-btn');
            const postcodeResults = document.getElementById('postcode-results');

            async function searchByPostcode() {
                const postcode = postcodeInput.value.trim();

                if (!postcode) {
                    postcodeResults.innerHTML = '<div class="error">Please enter a postcode</div>';
                    return;
                }

                if (postcode.length !== 4 || !/^\d{4}$/.test(postcode)) {
                    postcodeResults.innerHTML = '<div class="error">Please enter a valid 4-digit postcode</div>';
                    return;
                }

                showLoading('postcode-results');

                try {
                    const response = await fetch(`/api/search/suburbs?postcode=${postcode}`);
                    const data = await response.json();

                    if (!response.ok) {
                        throw new Error(data.error || 'Failed to fetch data');
                    }

                    if (data.suburbs.length === 0) {
                        postcodeResults.innerHTML = `
                    <div class="no-results">
                        No suburbs found for postcode ${postcode}
                    </div>
                `;
                        return;
                    }

                    postcodeResults.innerHTML = `
                <div class="results-header">
                    <div class="results-title">Suburbs for Postcode ${postcode}</div>
                    <div class="results-count">${data.count} result(s)</div>
                </div>
                <table class="results-table">
                    <thead>
                        <tr>
                            <th>Suburb</th>
                            <th>Postcode</th>
                            <th>State</th>
                            <th>AI Assistance</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${data.suburbs.map(suburb => `
                                    <tr data-suburb="${suburb.suburb}" data-postcode="${suburb.postcode}" data-state="${suburb.state}">
                                <td><strong>${suburb.suburb}</strong></td>
                                <td>${suburb.postcode}</td>
                                <td>${suburb.state}</td>
                                        <td><button type="button" class="luna-report-button" data-suburb="${suburb.suburb}" data-postcode="${suburb.postcode}" data-state="${suburb.state}">Ask Luna</button></td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            `;
                    
                    bindLunaButtons(postcodeResults);
                    bindSuburbRows(postcodeResults);
        } catch (error) {
            postcodeResults.innerHTML = handleAPIError(error);
        }
    }
    
    postcodeSearchBtn.addEventListener('click', searchByPostcode);
    postcodeInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') searchByPostcode();
    });
    
    // ============================================
    // Search by Suburb
    // ============================================
    
    const suburbInput = document.getElementById('suburb-input');
    const suburbSearchBtn = document.getElementById('suburb-search-btn');
    const suburbResults = document.getElementById('suburb-results');
    const autocompleteDiv = document.getElementById('suburb-autocomplete');
    
    async function searchBySuburb() {
        const suburb = suburbInput.value.trim();
        
        if (!suburb) {
            suburbResults.innerHTML = '<div class="error">Please enter a suburb name</div>';
            return;
        }
        
        showLoading('suburb-results');
        autocompleteDiv.innerHTML = ''; // Clear autocomplete
        
        try {
            const response = await fetch(`/api/search/postcodes?suburb=${encodeURIComponent(suburb)}`);
            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.error || 'Failed to fetch data');
            }
            
            if (data.results.length === 0) {
                suburbResults.innerHTML = `
                    <div class="no-results">
                        No postcodes found for suburb "${suburb}"
                    </div>
                `;
                return;
            }
            
            suburbResults.innerHTML = `
                <div class="results-header">
                    <div class="results-title">Results for "${suburb}"</div>
                    <div class="results-count">${data.count} result(s)</div>
                </div>
                <table class="results-table">
                    <thead>
                        <tr>
                            <th>Suburb</th>
                            <th>Postcode</th>
                            <th>State</th>
                            <th>AI Assistance</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${data.results.map(result => `
                            <tr data-suburb="${result.suburb}" data-postcode="${result.postcode}" data-state="${result.state}">
                                <td><strong>${result.suburb}</strong></td>
                                <td>${result.postcode}</td>
                                <td>${result.state}</td>
                                <td><button type="button" class="luna-report-button" data-suburb="${result.suburb}" data-postcode="${result.postcode}" data-state="${result.state}">Ask Luna</button></td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            `;
                    
                    bindLunaButtons(suburbResults);
                    bindSuburbRows(suburbResults);
        } catch (error) {
            suburbResults.innerHTML = handleAPIError(error);
        }
    }
    
    // Autocomplete for suburb search
    const autocompleteSuburbs = debounce(async (query) => {
        if (query.length < 2) {
            autocompleteDiv.innerHTML = '';
            return;
        }
        
        try {
            const response = await fetch(`/api/autocomplete/suburbs?q=${encodeURIComponent(query)}`);
            const data = await response.json();
            
            if (data.length === 0) {
                autocompleteDiv.innerHTML = '';
                return;
            }
            
            autocompleteDiv.innerHTML = data.map(item => `
                <div class="autocomplete-item" data-suburb="${item.suburb}" data-postcode="${item.postcode}" data-state="${item.state}">
                    <strong>${item.suburb}</strong> - ${item.postcode} (${item.state})
                </div>
            `).join('');
            
            // Add click handlers to autocomplete items
            document.querySelectorAll('.autocomplete-item').forEach(item => {
                item.addEventListener('click', () => {
                    suburbInput.value = item.dataset.suburb;
                    autocompleteDiv.innerHTML = '';
                    searchBySuburb();
                });
            });
        } catch (error) {
            console.error('Autocomplete error:', error);
        }
    }, 300);
    
    suburbInput.addEventListener('input', (e) => {
        autocompleteSuburbs(e.target.value);
    });
    
    suburbSearchBtn.addEventListener('click', searchBySuburb);
    suburbInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') searchBySuburb();
    });
    
    // Clear autocomplete when clicking outside
    document.addEventListener('click', (e) => {
        if (!e.target.closest('#suburb-input') && !e.target.closest('#suburb-autocomplete')) {
            autocompleteDiv.innerHTML = '';
        }
    });
});