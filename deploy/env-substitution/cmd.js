const fs = require('fs');
const path = require('path')
const allowedExtensions = ['.json', '.yml', '.yaml', '.csv', '.xml', '.properties', '.txt', '.html', '.htm'];
let clients = [];
if (process.env.CLIENTS) {
    clients = process.env.CLIENTS.split(',');
}

const processDirs = (dirPath) => {
    fs.readdirSync(dirPath).forEach(item => {
        const itemAbsPath = `${dirPath}/${item}`;
        const itemStat = fs.statSync(itemAbsPath);

        if (itemStat.isDirectory()) {
            processDirs(itemAbsPath);
        } else {
            if (allowedExtensions.includes(path.extname(itemAbsPath))) {
                fileEnvSubstitution(itemAbsPath);
            }
        }
    });
};

const fileEnvSubstitution = (itemAbsPath) => {
    let hydratedTemplate = fs.readFileSync(itemAbsPath, 'utf8');

    Object.entries(process.env).forEach(([name, value]) => {
        if (typeof value !== 'string') {
            // stringify strings adds surrounding quotes; we don't want that
            value = JSON.stringify(value)
        }

        // replace ${name}
        hydratedTemplate = hydratedTemplate.replace(new RegExp(`\\$\{${name}}`, 'g'), () => value);
        // replace $name
        hydratedTemplate = hydratedTemplate.replace(new RegExp(`\\$${name}`, 'g'), () => value);
    });


    fs.writeFileSync(itemAbsPath, hydratedTemplate);
};

const requireClientUuidAndSecrets = (clients) => {
    for (let client of clients) {
        const secretKey = `${client.toUpperCase()}_CLIENT_SECRET`;
        const uuidKey = `${client.toUpperCase()}_CLIENT_UUID`;
        for (const key of [secretKey, uuidKey]) {
            if (!(key in process.env) || process.env[key] === '') {
                throw new Error(`Missing canonical OpenBao input ${key}`);
            }
        }
    }
}

requireClientUuidAndSecrets(clients);

processDirs(process.env.FILE_PATH);
