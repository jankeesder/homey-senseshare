'use strict';

require('./helpers/no-network');
const { createHomey } = require('./helpers/fake-homey');

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const { createFakeFetch } = require('./helpers/fake-fetch');
const { OpenSenseMapClient } = require('../lib/OpenSenseMapClient');
const { AccountManager } = require('../lib/AccountManager');
const SenseShareApp = require('../app');
const SenseBoxDriver = require('../drivers/opensensemap/driver');

const BOX_A = 'a'.repeat(24);
const BOX_B = 'b'.repeat(24);
const SENSOR = 'c'.repeat(24);

function makeJwt() {
  const encode = (obj) => Buffer.from(JSON.stringify(obj)).toString('base64url');
  return `${encode({ alg: 'HS256' })}.${encode({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`;
}

const signInOk = { status: 200, json: { token: makeJwt(), refreshToken: 'r1' } };
/** A sign-in response that names the account, as openSenseMap sends it. */
const signInAs = (name, email) => ({
  status: 200,
  json: { token: makeJwt(), refreshToken: 'r1', data: { user: { name, email } } },
});
const boxes = {
  status: 200,
  json: {
    data: {
      boxes: [
        { _id: BOX_A, name: 'Tuin', exposure: 'outdoor', access_token: 'secret-a', sensors: [{ _id: SENSOR, title: 'Temperatuur', unit: '℃' }] },
        { _id: BOX_B, name: 'Balkon', exposure: 'indoor', access_token: 'secret-b', sensors: [] },
      ],
      boxes_count: 2,
    },
  },
};

/** A paired device as the driver sees it; records applyAccount calls. */
function fakeDevice(id, { accountKey = 'me@example.test', needsLogin = false } = {}) {
  return {
    applied: [],
    getData: () => ({ id }),
    getStoreValue: (key) => (key === 'accountKey' ? accountKey : null),
    needsLogin: () => needsLogin,
    async applyAccount(...args) { this.applied.push(args); },
  };
}

async function setup(responses, { existing = [] } = {}) {
  const homey = createHomey();
  const fetch = createFakeFetch(responses);
  const app = new SenseShareApp(homey);
  await app.onInit();
  app.client = new OpenSenseMapClient({ baseUrl: 'https://api.example.test', fetch });
  app.accounts = new AccountManager({ client: app.client, storage: homey.settings });
  app.getHomeyApi = async () => ({
    devices: {
      getDevices: async () => ({
        w: {
          id: 'w', name: 'Weerstation', zone: 'z', capabilitiesObj: { measure_temperature: { type: 'number', title: 'Temperatuur', units: '°C' } },
        },
      }),
    },
    zones: { getZones: async () => ({ z: { name: 'Tuin' } }) },
  });
  homey.app = app;

  const driver = new SenseBoxDriver();
  driver.homey = homey;
  const devices = existing.map((device) => (typeof device === 'string' ? fakeDevice(device) : device));
  driver.getDevices = () => devices;
  await driver.onInit();

  const handlers = {};
  const session = { setHandler(name, fn) { handlers[name] = fn; return this; } };
  await driver.onPair(session);
  return {
    driver, handlers, fetch, homey,
  };
}

describe('pairing', () => {
  it('shows a clear message for wrong credentials, without the password in logs or errors', async () => {
    const { handlers } = await setup([{ status: 403, json: { message: 'User and or password not valid!' } }]);

    await assert.rejects(handlers.login({ username: 'me@example.test', password: 'hunter2' }), (err) => {
      assert.equal(err.message, 'errors.invalid_credentials');
      return true;
    });
  });

  it('shows a clear message when openSenseMap is unreachable', async () => {
    const { handlers } = await setup([{ error: new TypeError('fetch failed') }]);
    await assert.rejects(handlers.login({ username: 'me@example.test', password: 'pw' }), { message: 'errors.network' });
  });

  it('lists the boxes with name and id', async () => {
    const { handlers } = await setup([signInOk, boxes]);
    await handlers.login({ username: 'me@example.test', password: 'pw' });

    const list = await handlers.list_devices();

    assert.deepEqual(list, [
      { name: `Tuin (${BOX_A})`, data: { id: BOX_A } },
      { name: `Balkon (${BOX_B})`, data: { id: BOX_B } },
    ]);
  });

  it('gives the link screen the selected boxes, sensors and Homey capabilities, but never an access token', async () => {
    const { handlers } = await setup([signInOk, boxes]);
    await handlers.login({ username: 'me@example.test', password: 'pw' });
    await handlers.list_devices();
    await handlers.list_devices_selection([{ data: { id: BOX_A } }]);

    const data = await handlers.get_link_data();

    assert.equal(data.mode, 'pair');
    assert.equal(data.selectionKnown, true);
    assert.deepEqual(data.boxes.map((b) => b.id), [BOX_A]);
    assert.equal(data.boxes[0].sensors[0].normalizedUnit, '°c');
    assert.equal(data.options[0].label, 'Weerstation – Temperatuur (measure_temperature)');
    assert.equal(data.options[0].normalizedUnits, '°c');
    assert.ok(!JSON.stringify(data).includes('secret-a'));
  });

  it('shows all boxes that are not yet added when the selection is unknown', async () => {
    const { handlers } = await setup([signInOk, boxes], { existing: [BOX_B] });
    await handlers.login({ username: 'me@example.test', password: 'pw' });
    await handlers.list_devices();

    const data = await handlers.get_link_data();

    assert.equal(data.selectionKnown, false);
    assert.deepEqual(data.boxes.map((b) => b.id), [BOX_A]);
  });

  it('builds devices with the mapping in the store and keeps the access token server-side', async () => {
    const { handlers, driver } = await setup([signInOk, boxes]);
    await handlers.login({ username: 'me@example.test', password: 'pw' });
    await handlers.list_devices();

    const [device] = await handlers.build_devices({ boxes: [{ id: BOX_A, selection: { [SENSOR]: 'w|measure_temperature' } }] });

    assert.deepEqual(device, {
      name: 'Tuin',
      data: { id: BOX_A },
      store: { accountKey: 'me@example.test', mapping: { [SENSOR]: { deviceId: 'w', capabilityId: 'measure_temperature' } } },
      settings: { box_id: BOX_A, account: 'me@example.test' },
    });
    assert.equal(driver.takeRememberedBox(BOX_A).accessToken, 'secret-a');
    assert.equal(driver.takeRememberedBox(BOX_A), null);
  });

  it('forgets the box details (with the access token) when pairing closes before the device took them', async () => {
    const { handlers, driver } = await setup([signInOk, boxes]);
    await handlers.login({ username: 'me@example.test', password: 'pw' });
    await handlers.list_devices();
    await handlers.build_devices({ boxes: [{ id: BOX_A, selection: {} }] });

    await handlers.disconnect();

    assert.equal(driver.takeRememberedBox(BOX_A), null);
  });

  it('uses the e-mail address openSenseMap reports, also when signing in with the user name', async () => {
    const { handlers, homey } = await setup([signInAs('jankees', 'Me@Example.test'), boxes]);
    await handlers.login({ username: 'jankees', password: 'pw' });
    await handlers.list_devices();

    const [device] = await handlers.build_devices({ boxes: [{ id: BOX_A, selection: {} }] });

    assert.equal(device.store.accountKey, 'me@example.test');
    assert.equal(device.settings.account, 'Me@Example.test');
    assert.deepEqual(Object.keys(homey.settings.get('accounts')), ['me@example.test']);
  });

  it('lets one sign-in continue the other boxes of the account, under either name', async () => {
    const byName = fakeDevice(BOX_A, { accountKey: 'jankees' });
    const waiting = fakeDevice(BOX_B, { accountKey: 'me@example.test', needsLogin: true });
    const fine = fakeDevice('d'.repeat(24), { accountKey: 'me@example.test' });
    const otherAccount = fakeDevice('e'.repeat(24), { accountKey: 'someone@example.test', needsLogin: true });
    const { handlers, homey } = await setup([signInAs('jankees', 'me@example.test')], {
      existing: [byName, waiting, fine, otherAccount],
    });
    // Stored by 1.0.4 when a box was paired with the user name.
    homey.settings.set('accounts', { jankees: { email: 'jankees', token: 'old', refreshToken: 'old' } });

    await handlers.login({ username: 'me@example.test', password: 'pw' });

    assert.deepEqual(byName.applied, [['me@example.test', 'me@example.test']]);
    assert.deepEqual(waiting.applied, [['me@example.test', 'me@example.test']]);
    assert.deepEqual(fine.applied, []);
    assert.deepEqual(otherAccount.applied, []);
    assert.deepEqual(Object.keys(homey.settings.get('accounts')), ['me@example.test']);
  });

  it('registers the Flow cards', async () => {
    const { homey } = await setup([]);
    assert.equal(typeof homey.cards.upload_now.runListener, 'function');
    assert.equal(typeof homey.cards.send_value.runListener, 'function');
    assert.equal(typeof homey.cards.send_value.autocomplete.sensor, 'function');
  });
});

describe('repair', () => {
  it('signs in again with the account e-mail address and continues the other boxes of the account', async () => {
    const sibling = fakeDevice(BOX_B, { accountKey: 'me@example.test', needsLogin: true });
    const repaired = fakeDevice(BOX_A, { accountKey: 'jankees', needsLogin: true });
    const { driver } = await setup([], { existing: [sibling, repaired] });
    driver.homey.app.client = new OpenSenseMapClient({
      baseUrl: 'https://api.example.test',
      fetch: createFakeFetch([signInAs('jankees', 'me@example.test'), boxes]),
    });
    driver.homey.app.accounts = new AccountManager({ client: driver.homey.app.client, storage: driver.homey.settings });
    const handlers = {};
    await driver.onRepair({ setHandler(name, fn) { handlers[name] = fn; } }, repaired);

    await handlers.login({ username: 'jankees', password: 'pw' });

    const [key, email, box] = repaired.applied.at(-1);
    assert.deepEqual([key, email, box.id, box.accessToken], ['me@example.test', 'me@example.test', BOX_A, 'secret-a']);
    assert.deepEqual(sibling.applied, [['me@example.test', 'me@example.test']]);
  });
});
