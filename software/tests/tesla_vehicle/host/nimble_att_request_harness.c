/* F2: inject peer ATT PDUs into the real NimBLE ble_att.c / ble_att_svr.c / ble_att_cmd.c of the pinned SDK
 * (compiled for the host with the SDK's own sdkconfig.h: BLE_GATTS=0, BLE_GATTC=1, BLE_DEFER_CONN_EVENTS=1).
 * Only the layers BELOW ATT are host fakes: a single-segment mbuf, one connection/ATT channel, and
 * ble_l2cap_tx(), which records every PDU NimBLE would put on the air. Client response handlers are
 * counting stubs (they are not under test). Exit 0 = every case passed; the first failure exits 1. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ble_hs_priv.h"

#if MYNEWT_VAL(BLE_GATTS)
#error "harness must use the client-only SDK configuration"
#endif

/* ---- single-segment mbuf (just the operations the code under test uses) ---- */
#define CAP 256
static int allocated, freed;
static struct os_mbuf *mb_new(void)
{
    struct os_mbuf *om = calloc(1, sizeof(struct os_mbuf) + sizeof(struct os_mbuf_pkthdr) + CAP);
    om->om_pkthdr_len = sizeof(struct os_mbuf_pkthdr);
    om->om_data = om->om_databuf + om->om_pkthdr_len + 16;
    allocated++;
    return om;
}
static uint8_t *mb_end(struct os_mbuf *om) { return om->om_databuf + om->om_pkthdr_len + CAP; }
int os_mbuf_free_chain(struct os_mbuf *om) { if (om) { freed++; free(om); } return 0; }
void os_mbuf_adj(struct os_mbuf *om, int req_len)
{
    int n = req_len < 0 ? -req_len : req_len;
    if (n > om->om_len) n = om->om_len;
    if (req_len >= 0) om->om_data += n;
    om->om_len -= n;
    OS_MBUF_PKTLEN(om) -= n;
}
int os_mbuf_copydata(const struct os_mbuf *om, int off, int len, void *dst)
{
    if (off < 0 || len < 0 || off + len > om->om_len) return -1;
    memcpy(dst, om->om_data + off, len);
    return 0;
}
void *os_mbuf_extend(struct os_mbuf *om, uint16_t len)
{
    if (om->om_data + om->om_len + len > mb_end(om)) return NULL;
    void *p = om->om_data + om->om_len;
    om->om_len += len;
    OS_MBUF_PKTLEN(om) += len;
    return p;
}
int os_mbuf_appendfrom(struct os_mbuf *dst, const struct os_mbuf *src, uint16_t off, uint16_t len)
{
    void *p = os_mbuf_extend(dst, len);
    return p ? os_mbuf_copydata(src, off, len, p) : -1;
}
struct os_mbuf *os_msys_get_pkthdr(uint16_t dsize, uint16_t user_hdr_len) { (void)dsize; (void)user_hdr_len; return mb_new(); }
struct os_mbuf *ble_hs_mbuf_l2cap_pkt(void) { return mb_new(); }
int ble_hs_mbuf_pullup_base(struct os_mbuf **om, int base_len) { return OS_MBUF_PKTLEN(*om) < base_len ? BLE_HS_EBADDATA : 0; }

/* ---- one connection with its fixed ATT channel ---- */
static struct ble_hs_conn conn;
static struct ble_l2cap_chan chan;
static int locks;
void ble_hs_lock(void) { locks++; }
void ble_hs_unlock(void) { locks--; }
struct ble_hs_conn *ble_hs_conn_find(uint16_t h) { return h == 1 ? &conn : NULL; }
struct ble_hs_conn *ble_hs_conn_find_assert(uint16_t h) { return ble_hs_conn_find(h); }
struct ble_hs_conn *ble_hs_conn_find_by_idx(int i) { return i == 0 ? &conn : NULL; }
struct ble_l2cap_chan *ble_hs_conn_chan_find_by_scid(struct ble_hs_conn *c, uint16_t cid) { (void)c; return cid == BLE_L2CAP_CID_ATT ? &chan : NULL; }
int ble_hs_misc_conn_chan_find(uint16_t h, uint16_t cid, struct ble_hs_conn **c, struct ble_l2cap_chan **ch)
{
    if (h != 1 || cid != BLE_L2CAP_CID_ATT) return BLE_HS_ENOTCONN;
    if (c) *c = &conn;
    if (ch) *ch = &chan;
    return 0;
}
int ble_hs_misc_conn_chan_find_reqd(uint16_t h, uint16_t cid, struct ble_hs_conn **c, struct ble_l2cap_chan **ch)
{ return ble_hs_misc_conn_chan_find(h, cid, c, ch); }
struct ble_l2cap_chan *ble_l2cap_chan_alloc(uint16_t h) { (void)h; return &chan; }
uint16_t ble_l2cap_get_conn_handle(struct ble_l2cap_chan *c) { return c->conn_handle; }
bool ble_l2cap_is_mtu_req_sent(const struct ble_l2cap_chan *c) { (void)c; return false; }

/* ---- the air: every PDU the host transmits ---- */
static uint8_t tx[8][CAP]; static int tx_len[8], tx_count;
int ble_l2cap_tx(struct ble_hs_conn *c, struct ble_l2cap_chan *ch, struct os_mbuf *om)
{
    (void)c; (void)ch;
    if (tx_count < 8) { tx_len[tx_count] = om->om_len; memcpy(tx[tx_count], om->om_data, om->om_len); }
    tx_count++;
    os_mbuf_free_chain(om);
    return 0;
}

/* ---- not under test ---- */
struct ble_hs_cfg ble_hs_cfg;
void *nimble_mem_calloc(size_t n, size_t s) { return calloc(n, s); }
void nimble_mem_free(void *p) { free(p); }
static int client_rx;
#define CLT(name) int name(uint16_t h, uint16_t cid, struct os_mbuf **om) { (void)h; (void)cid; client_rx++; os_mbuf_free_chain(*om); *om = NULL; return 0; }
CLT(ble_att_clt_rx_error) CLT(ble_att_clt_rx_exec_write) CLT(ble_att_clt_rx_find_info) CLT(ble_att_clt_rx_find_type_value)
CLT(ble_att_clt_rx_mtu) CLT(ble_att_clt_rx_prep_write) CLT(ble_att_clt_rx_read) CLT(ble_att_clt_rx_read_blob)
CLT(ble_att_clt_rx_read_group_type) CLT(ble_att_clt_rx_read_mult) CLT(ble_att_clt_rx_read_mult_var)
CLT(ble_att_clt_rx_read_type) CLT(ble_att_clt_rx_write)
static int gap_notify;
void ble_gap_notify_rx_event(uint16_t h, uint16_t attr, struct os_mbuf *om, int is_indication)
{ (void)h; (void)attr; (void)is_indication; gap_notify++; os_mbuf_free_chain(om); }

/* ---- cases ---- */
static int failures;
static void reset(void)
{
    memset(&conn, 0, sizeof conn); memset(&chan, 0, sizeof chan);
    conn.bhc_handle = 1; conn.bhc_connect_delivered = 1;
    chan.conn_handle = 1; chan.scid = chan.dcid = BLE_L2CAP_CID_ATT; chan.my_mtu = 23; chan.peer_mtu = 0;
    tx_count = 0; client_rx = 0; gap_notify = 0;
}
static void inject(const uint8_t *pdu, int len)
{
    struct os_mbuf *om = mb_new();
    memcpy(os_mbuf_extend(om, len), pdu, len);
    ble_att_rx_extended(1, BLE_L2CAP_CID_ATT, &om);
    os_mbuf_free_chain(om); /* whatever the code under test left */
}
static void expect(const char *name, int ok)
{
    printf("%s %s\n", ok ? "PASS" : "FAIL", name);
    if (!ok) failures++;
}
static int is_error_rsp(int i, uint8_t req, uint8_t code)
{
    return tx_count > i && tx_len[i] == 5 && tx[i][0] == BLE_ATT_OP_ERROR_RSP && tx[i][1] == req &&
           tx[i][2] == 0 && tx[i][3] == 0 && tx[i][4] == code;
}
int main(void)
{
    static const struct { const char *name; uint8_t pdu[8]; int len; } requests[] = {
        {"MTU_REQ(512)", {BLE_ATT_OP_MTU_REQ, 0x00, 0x02}, 3},
        {"READ_REQ(handle 3)", {BLE_ATT_OP_READ_REQ, 0x03, 0x00}, 3},
        {"FIND_INFO_REQ", {BLE_ATT_OP_FIND_INFO_REQ, 0x01, 0x00, 0xff, 0xff}, 5},
        {"READ_GROUP_TYPE_REQ(primary)", {BLE_ATT_OP_READ_GROUP_TYPE_REQ, 0x01, 0x00, 0xff, 0xff, 0x00, 0x28}, 7},
        {"WRITE_REQ", {BLE_ATT_OP_WRITE_REQ, 0x05, 0x00, 0x01}, 4},
    };
    for (unsigned i = 0; i < sizeof requests / sizeof requests[0]; ++i) {
        reset(); allocated = freed = 0;
        inject(requests[i].pdu, requests[i].len);
        char n[96];
        snprintf(n, sizeof n, "%s -> exactly one ERROR_RSP(req,0x0000,REQUEST_NOT_SUPPORTED)", requests[i].name);
        expect(n, tx_count == 1 && is_error_rsp(0, requests[i].pdu[0], BLE_ATT_ERR_REQ_NOT_SUPPORTED));
        snprintf(n, sizeof n, "%s -> no mbuf leak, lock balanced", requests[i].name);
        expect(n, allocated == freed && locks == 0);
    }
    reset();
    inject((const uint8_t[]){BLE_ATT_OP_MTU_REQ, 0x00, 0x02}, 3);
    expect("MTU_REQ answer keeps ATT MTU unchanged (my 23, peer not set, no TXED_MTU flag)",
           chan.my_mtu == 23 && chan.peer_mtu == 0 && !(chan.flags & BLE_L2CAP_CHAN_F_TXED_MTU));
    /* Commands, confirmations and responses never get a reply. */
    reset(); inject((const uint8_t[]){BLE_ATT_OP_WRITE_CMD, 0x05, 0x00, 0x01}, 4);
    expect("WRITE_CMD -> no reply", tx_count == 0);
    reset(); inject((const uint8_t[]){BLE_ATT_OP_INDICATE_RSP}, 1);
    expect("Handle Value Confirmation -> no reply", tx_count == 0);
    reset(); inject((const uint8_t[]){BLE_ATT_OP_MTU_RSP, 0x17, 0x00}, 3);
    expect("MTU_RSP -> client handler, no reply", tx_count == 0 && client_rx == 1);
    reset(); inject((const uint8_t[]){BLE_ATT_OP_NOTIFY_REQ, 0x10, 0x00, 0xaa}, 4);
    expect("Notification -> delivered to GAP, no reply", tx_count == 0 && gap_notify == 1);
    /* Deferred-connect path with a full defer queue: requests are answered, not dropped. */
    reset(); allocated = freed = 0;
    conn.bhc_connect_delivered = 0; conn.bhc_deferred_att_cnt = BLE_HS_CONN_DEFERRED_EVENT_MAX;
    inject((const uint8_t[]){BLE_ATT_OP_MTU_REQ, 0x00, 0x02}, 3);
    expect("defer queue full: MTU_REQ -> ERROR_RSP(INSUFFICIENT_RESOURCES)",
           tx_count == 1 && is_error_rsp(0, BLE_ATT_OP_MTU_REQ, BLE_ATT_ERR_INSUFFICIENT_RES) && allocated == freed);
    reset(); conn.bhc_connect_delivered = 0; conn.bhc_deferred_att_cnt = BLE_HS_CONN_DEFERRED_EVENT_MAX;
    inject((const uint8_t[]){BLE_ATT_OP_NOTIFY_REQ, 0x10, 0x00, 0xaa}, 4);
    expect("defer queue full: notification dropped without reply", tx_count == 0);
    printf("%d failure(s)\n", failures);
    return failures ? 1 : 0;
}
