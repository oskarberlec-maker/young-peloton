import { beforeEach, describe,expect,it } from 'vitest';
import { extractNewConfirmations,extractSavedRaceChanges,pendingForSubscription,pushMessage,validSaved2026,validSavedRaces,validateSubscription } from './push-server';
import type { StoredSubscription } from './push-server';

const testSubscription={
  endpoint:'https://fcm.googleapis.com/fcm/send/example',
  expirationTime:null,
  keys:{p256dh:'A'.repeat(87),auth:'B'.repeat(22)},
};

async function fingerprint(id:string) {
  const key=await crypto.subtle.importKey('raw',new TextEncoder().encode('test-only-push-key'),
    {name:'HMAC',hash:'SHA-256'},false,['sign']);
  const hash=await crypto.subtle.sign('HMAC',key,new TextEncoder().encode(id));
  return Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('');
}

beforeEach(()=>{process.env['VAPID_PRIVATE_KEY']='test-only-push-key';});

describe('2026 to 2027 push notification safety',()=>{
  it('only accepts public HTTPS endpoints from trusted push services',()=>{
    expect(validateSubscription(testSubscription)?.endpoint).toBe(testSubscription.endpoint);
    expect(validateSubscription({...testSubscription,endpoint:'http://fcm.googleapis.com/send'})).toBeNull();
    expect(validateSubscription({...testSubscription,endpoint:'https://fcm.googleapis.com.attacker.com/send'})).toBeNull();
    expect(validateSubscription({...testSubscription,endpoint:'https://127.0.0.1/send'})).toBeNull();
  });
  it('filters saved 2026 IDs and rejects unexpected payloads',()=>{
    expect(validSaved2026(['BG-RACE-123','BG-RACE-123'])).toEqual(['BG-RACE-123']);
    expect(validSaved2026(['BG-RACE-123','uci-2027-1234'])).toBeNull();
    expect(validSaved2026(['OK','<script>'])).toBeNull();
  });
  it('announces only published new 2027 editions for IDs watched before the announcement',async()=>{
    const history={changes:[
      {raceId:'uci-2027-999',at:'2026-11-07T07:00:00Z',before:null,
        after:{id:'uci-2027-999',source2026Id:'BG-RACE-123',date:'2027-05-20'}},
      {raceId:'uci-2027-998',at:'2026-11-07T07:00:00Z',before:null,
        after:{id:'uci-2027-998',date:'2027-03-20'}},
      {raceId:'uci-2027-997',at:'2026-11-07T07:00:00Z',before:{date:'2027-04-20'},after:{date:'2027-04-21'}},
    ]};
    const published={confirmed2027:{
      'uci-2027-999':{date:'2027-05-20',enddate:'2027-05-20',name:'Example Junior race',source2026Id:'BG-RACE-123',sourceUrl:'https://www.uci.org/competition-details/2027/ROA/999'},
      'uci-2027-998':{date:'2027-03-20',enddate:'2027-03-20',name:'Unlinked',source2026Id:'',sourceUrl:'https://www.uci.org/competition-details/2027/ROA/998'},
    }};
    const events=extractNewConfirmations(history,published);
    expect(events.map(e=>e.id)).toEqual(['uci-2027-999']);
    const entry:StoredSubscription={
      subscription:testSubscription,saved2026Hashes:[await fingerprint('BG-RACE-123')],sent:[],
      createdAt:'2026-11-06T08:00:00Z',updatedAt:'2026-11-06T08:00:00Z',
    };
    expect((await pendingForSubscription(entry,events)).map(x=>x.id)).toEqual(['uci-2027-999']);
    expect(await pendingForSubscription({...entry,sent:['uci-2027-999']},events)).toEqual([]);
    expect(await pendingForSubscription({...entry,createdAt:'2026-11-08T08:00:00Z'},events)).toEqual([]);
    expect(await pendingForSubscription({...entry,saved2026Hashes:[await fingerprint('OTHER')]},events)).toEqual([]);
    expect(pushMessage(events[0]!)).toMatchObject({type:'confirmed-2027',title:'Young Peloton: 2027 date confirmed'});
  });
  it('announces a 2028 edition to whoever saved the 2027 or the 2026 race',async()=>{
    const race={date:'2028-05-18',enddate:'2028-05-18',name:'Example Junior race',sourceUrl:'https://www.uci.org/competition-details/2028/ROA/9'};
    const published={confirmed2027:{'uci-2027-999':{...race,date:'2027-05-20',enddate:'2027-05-20',source2026Id:'BG-RACE-123'}},
      confirmed2028:{'uci-2028-9':{...race,source2026Id:'uci-2027-999'}}};
    const events=extractNewConfirmations({changes:[{raceId:'uci-2028-9',at:'2027-11-07T07:00:00Z',before:null,after:{date:'2028-05-18'}}]},published);
    const entry=async(id:string):Promise<StoredSubscription>=>({
      subscription:testSubscription,saved2026Hashes:[],savedRaceHashes:[await fingerprint(id)],sent:[],
      createdAt:'2027-01-06T08:00:00Z',updatedAt:'2027-01-06T08:00:00Z',
    });
    for(const id of ['uci-2027-999','BG-RACE-123'])
      expect((await pendingForSubscription(await entry(id),events)).map(x=>x.id)).toEqual(['uci-2028-9']);
    expect(await pendingForSubscription(await entry('OTHER'),events)).toEqual([]);
    expect(pushMessage(events[0]!)).toMatchObject({type:'confirmed-2028',title:'Young Peloton: 2028 date confirmed',body:'Example Junior race — 2028-05-18'});
    expect(validSaved2026(['uci-2028-9'])).toBeNull();
  });
});

describe('saved 2027 race change alerts',()=>{
  const history={changes:[
    {raceId:'uci-2027-79986',at:'2026-12-02T05:00:00Z',before:{date:'2027-10-17',enddate:'2027-10-17'},after:{date:'2027-10-18',enddate:'2027-10-18'}},
    {raceId:'uci-2027-80539',at:'2026-12-02T05:00:00Z',before:{state:'active'},after:{state:'cancelled'}},
    {raceId:'uci-2027-80121',at:'2026-12-02T05:00:00Z',before:{place:'X'},after:{place:'Y'}},
    {raceId:'uci-2027-80206',at:'2026-12-02T05:00:00Z',before:{date:'2027-03-07'},after:{date:'2027-03-08'}},
    {raceId:'uci-2027-404',at:'2026-12-02T05:00:00Z',before:{date:'2027-03-07'},after:{date:'2027-03-08'}},
  ]};
  const published={races:{
    'uci-2027-79986':{fields:{date:'2027-10-18',enddate:'2027-10-18'}},
    'uci-2027-80539':{fields:{state:'cancelled'}},
    'uci-2027-80121':{fields:{place:'Y'}},
    'uci-2027-404':{fields:{date:'2027-03-08'}},
  }};
  it('announces published date changes and cancellations of known upcoming 2027 races only',()=>{
    const changes=extractSavedRaceChanges(history,published,'2026-12-02');
    expect(changes.map(c=>[c.raceId,c.date,c.cancelled])).toEqual([
      ['uci-2027-79986','2027-10-18',false],
      ['uci-2027-80539','2027-02-28',true],
    ]);
    expect(changes[0]!.name).toBe('Chrono des Nations');
    expect(extractSavedRaceChanges(history,published,'2027-11-01')).toEqual([]);
  });
  it('notifies only devices that saved the changed race',async()=>{
    const changes=extractSavedRaceChanges(history,published,'2026-12-02');
    const entry:StoredSubscription={
      subscription:testSubscription,saved2026Hashes:[],savedRaceHashes:[await fingerprint('uci-2027-79986')],sent:[],
      createdAt:'2026-12-01T08:00:00Z',updatedAt:'2026-12-01T08:00:00Z',
    };
    const pending=await pendingForSubscription(entry,changes);
    expect(pending.map(c=>c.raceId)).toEqual(['uci-2027-79986']);
    expect(await pendingForSubscription({...entry,sent:[pending[0]!.id]},changes)).toEqual([]);
    const legacy:StoredSubscription={subscription:testSubscription,saved2026Hashes:[],sent:[],createdAt:entry.createdAt,updatedAt:entry.updatedAt};
    expect(await pendingForSubscription(legacy,changes)).toEqual([]);
    expect(pushMessage(pending[0]!)).toMatchObject({type:'race-change',title:'Young Peloton: saved race date changed'});
  });
  it('announces a date change of a 2028 race',()=>{
    const id='confirmed-2028-1234567890abcdef1234';
    const changes=extractSavedRaceChanges(
      {changes:[{raceId:id,at:'2028-01-10T05:00:00Z',before:{date:'2028-04-02'},after:{date:'2028-04-09'}}]},
      {races:{[id]:{fields:{date:'2028-04-09',enddate:'2028-04-09'}}},confirmed2027:{},confirmed2028:{[id]:{name:'Junior Ronde',date:'2028-04-02',enddate:'2028-04-02'}}},'2028-01-11');
    expect(changes.map(c=>[c.raceId,c.date,c.name])).toEqual([[id,'2028-04-09','Junior Ronde']]);
  });
  it('accepts saved 2027 IDs in the full saved list but still rejects markup',()=>{
    expect(validSavedRaces(undefined)).toEqual([]);
    expect(validSavedRaces(['uci-2027-1','BG-1','BG-1'])).toEqual(['uci-2027-1','BG-1']);
    expect(validSavedRaces(['<x>'])).toBeNull();
  });
});
