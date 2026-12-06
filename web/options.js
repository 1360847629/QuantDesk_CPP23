// Expiration cash flows for one purchased contract and an optional sold call.
function optionOutcome(position, strike, premium, spot, upper, credit) {
    if (![strike, premium, spot].every(Number.isFinite) || strike <= 0 || premium <= 0 || spot < 0) {
        throw Error('Enter positive strike and premium values and a nonnegative settlement price.');
    }
    let debit = premium;
    let intrinsic = position === 'put' ? Math.max(strike - spot, 0) : Math.max(spot - strike, 0);
    if (position === 'spread') {
        debit -= credit;
        if (![upper, credit].every(Number.isFinite) || upper <= strike || credit < 0 ||
            debit <= 0 || debit >= upper - strike) {
            throw Error('The sold strike must be higher. Enter a positive net debit below the strike difference.');
        }
        intrinsic -= Math.max(spot - upper, 0);
    }
    const breakeven = position === 'put' ? strike - debit : strike + debit;
    return {profit: (intrinsic - debit) * 100, breakeven, risk: debit * 100};
}
if (typeof module !== 'undefined') module.exports = optionOutcome;
if (typeof document !== 'undefined') {
    const field = id => document.getElementById(id);
    const value = id => field(id).valueAsNumber;
    const display = () => {
        const position = field('option-type').value;
        field('short-leg').hidden = position !== 'spread';
        try {
            const result = optionOutcome(position, value('strike'), value('premium'), value('settle'), value('upper'), value('credit'));
            const even = result.breakeven < 0 ? 'unreachable' : '$' + result.breakeven.toFixed(2);
            field('option-result').textContent = 'Expiration P&L $' + result.profit.toFixed(2) +
                ' · Break-even ' + even + ' · Premium at risk $' + result.risk.toFixed(2);
        } catch (e) {
            field('option-result').textContent = e.message;
        }
    };
    field('option-form').addEventListener('input', display);
    field('option-form').onsubmit = event => { event.preventDefault(); display(); };
    display();
}
function replayContracts(text) {
    const lines = text.trim().split(/\r?\n/);
    if (lines.shift() !== 'expiry,position,strike,premium,settle,upper,credit' || !lines.length) {
        throw Error('Use the example CSV header and include at least one contract.');
    }
    return lines.map((line, index) => {
        const fields = line.split(',');
        const [expiry, position] = fields;
        const numeric = fields.slice(2).map(v => v.trim() ? Number(v) : NaN);
        if (fields.length !== 7 || !/^\d{4}-\d{2}-\d{2}$/.test(expiry) ||
            !['call','put','spread'].includes(position)) throw Error('Invalid contract on row ' + (index + 2));
        const result = optionOutcome(position, ...numeric);
        return {expiry, position, settlement: numeric[2], profit: result.profit};
    });
}
if (typeof module !== 'undefined') module.exports.replay = replayContracts;
if (typeof document !== 'undefined') {
    const fileInput = document.getElementById('option-file');
    const message = document.getElementById('replay-result');
    const ledger = document.getElementById('option-ledger');
    async function replay(file) {
        try {
            if (file && file.size > 4 * 1024 * 1024) throw Error('Use a CSV under 4 MiB.');
            const contracts = replayContracts(file ? await file.text() : await (await fetch('option-cases.csv')).text());
            const total = contracts.reduce((sum, c) => sum + c.profit, 0);
            message.textContent = (file ? file.name : 'Synthetic examples') + ' · ' + contracts.length +
                ' contracts · Total expiration P&L $' + total.toFixed(2) + ' · Showing last 200 rows';
            ledger.replaceChildren();
            for (const contract of contracts.slice(-200)) {
                const row = ledger.insertRow();
                for (const value of [contract.expiry, contract.position, contract.settlement, contract.profit.toFixed(2)])
                    row.insertCell().textContent = value;
            }
        } catch (error) {
            message.textContent = error.message;
            ledger.replaceChildren();
        }
    }
    fileInput.onchange = () => { if (fileInput.files.length) replay(fileInput.files[0]); };
    document.getElementById('example-replay').onclick = () => replay(null);
}
