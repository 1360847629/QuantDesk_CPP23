async function wasmBacktest(args) {
    const output = [];
    const errors = [];

    const engine = await createEngine({
        print: text => output.push(text),
        printErr: text => errors.push(text)
    });

    const dataset = args.asset === 'crypto'
        ? 'crypto.csv'
        : 'demo.csv';

    let csvText = args.csv;

    if (csvText == null) {
        const response = await fetch('./data/' + dataset);

        if (!response.ok) {
            throw new Error('Cannot load market data');
        }

        csvText = await response.text();
    }

    engine.FS.writeFile('/input.csv', csvText);

    const status = engine.callMain([
        '/input.csv',
        String(args.fast),
        String(args.slow),
        String(args.capital),
        String(args.fee),
        String(args.slippage),
        String(args.periods),
        String(args.strategy)
    ]);

    if (status || errors.length) {
        throw new Error(errors.join('\n') || 'Backtest failed');
    }

    return JSON.parse(output.join('\n'));
}let engineLoader;

async function wasmFetch(url, options) {
    try {
        if (!engineLoader) {
            engineLoader = new Promise((resolve, reject) => {
                const script = document.createElement('script');
                script.src = './engine.js';
                script.onload = resolve;
                script.onerror = () => reject(
                    new Error('Cannot load WebAssembly engine')
                );
                document.head.appendChild(script);
            });
        }

        await engineLoader;
        const data = await wasmBacktest(
            JSON.parse(options.body)
        );

        return {
            ok: true,
            json: async () => data
        };
    } catch (error) {
        return {
            ok: false,
            json: async () => ({
                error: error.message
            })
        };
    }
}