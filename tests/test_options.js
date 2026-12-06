const assert = require('node:assert/strict');
const calculate = require('../web/options.js');
const fs = require('node:fs');
const cases = fs.readFileSync(require.resolve('../web/option-cases.csv'), 'utf8');
for (const [position, spot, expected] of [
    ['call', 0, -400], ['call', 104, 0], ['call', 108, 400],
    ['put', 0, 9600], ['put', 96, 0], ['put', 108, -400],
    ['spread', 90, -300], ['spread', 103, 0], ['spread', 108, 500], ['spread', 120, 700]
]) assert.equal(calculate(position, 100, 4, spot, 110, 1).profit, expected);
assert.throws(() => calculate('spread', 100, 4, 120, 90, 1));
assert.deepEqual(calculate.replay(cases).map(row => row.profit), [400, -400, 700]);
assert.throws(() => calculate.replay(cases.replace('call,100,4','call,100,')));
console.log('Expiration payoff, spread boundaries, and CSV replay checks passed.');
