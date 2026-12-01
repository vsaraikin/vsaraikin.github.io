---
title: "FIX Protocol: The Language of Electronic Trading"
date: 2026-01-07
lastmod: 2026-12-01
draft: false
description: "A deep dive into the Financial Information eXchange protocol: message structure, session management, and a practical Go implementation connecting to Binance."
tags: ["trading", "protocols", "golang", "binance"]
---

Trading systems mostly talk to each other in FIX.

The Financial Information eXchange (FIX) protocol is the common language of electronic trading. Every major exchange, broker, and trading platform speaks it. When you place an order through your broker, there's a good chance FIX messages are flowing somewhere in the chain.

This article explains what FIX is and how it works, then walks through a Go client that connects to Binance's FIX API.

## A brief history

In 1992, traders at Fidelity Investments were communicating with Salomon Brothers over the phone. Orders got lost, information went to the wrong trader, and context disappeared when people hung up.

Robert Lamoureux and Chris Morstatt at Fidelity created FIX to replace those calls with machine-readable data.

```text
1992: Work starts (Fidelity + Salomon Brothers)
1994: FIX 2.7 - First published version
1996: FIX 4.0
2000: FIX 4.2 - Most widely adopted version
2001: FIX 4.3 - Added fixed income support
2003: FIX 4.4 - Enhanced market data
2006: FIX 5.0 - Split session/application layers
```

Today, FIX is managed by FIX Trading Community, a non-profit with more than 270 member firms. It's an open standard with no licensing fees and no vendor lock-in.

## Why FIX matters

FIX dominates for a few reasons.

Standardization comes first. Before FIX, every broker had a proprietary protocol, and connecting to 10 brokers meant maintaining 10 different integrations. With FIX, you implement once and connect to everyone.

FIX is also reliable. It includes sequence numbers, heartbeats, and message recovery, so if a connection drops, both sides know exactly which messages need to be resent.

It covers the entire trade lifecycle:

- Pre-trade: quotes, market data, indications of interest
- Trade: orders, executions, cancellations
- Post-trade: allocations, confirmations, settlement

And despite being text-based, FIX is fast enough for most trading. For ultra-low latency, there's FAST (FIX Adapted for STreaming) and SBE (Simple Binary Encoding).

## Protocol architecture

FIX operates on two layers:

![FIX Protocol Layers](static/fix-protocol-layers.svg)
*Business messages ride on the session layer, which in turn sits on a plain TCP byte stream.*

The session layer handles connection management, authentication, message sequencing, and recovery. It keeps the conversation reliable.

The application layer carries the business messages: orders, executions, market data. This is what traders care about.

Starting with FIX 5.0, these layers were formally separated into FIXT (session) and FIX (application), allowing different application versions over the same session protocol.

## Message structure

Every FIX message follows the same pattern:

```text
Header + Body + Trailer
```

Fields are `tag=value` pairs separated by the SOH character (ASCII 0x01, often shown as `|` or `^`).

### A real message

Here's a New Order Single (buying 7000 shares of MSFT):

```text
8=FIX.4.4|9=148|35=D|34=1080|49=TESTBUY1|52=20180920-18:14:19.508|
56=TESTSELL1|11=636730640278898634|15=USD|21=2|38=7000|40=1|54=1|
55=MSFT|60=20180920-18:14:19.492|10=092|
```

Field by field:

### Header fields (required)

| Tag | Name         | Value                 | Meaning                    |
| --- | ------------ | --------------------- | -------------------------- |
| 8   | BeginString  | FIX.4.4               | Protocol version           |
| 9   | BodyLength   | 148                   | Message body size in bytes |
| 35  | MsgType      | D                     | New Order Single           |
| 34  | MsgSeqNum    | 1080                  | Sequence number            |
| 49  | SenderCompID | TESTBUY1              | Who's sending              |
| 52  | SendingTime  | 20180920-18:14:19.508 | When it was sent           |
| 56  | TargetCompID | TESTSELL1             | Who should receive         |

### Body fields (message-specific)

| Tag | Name         | Value                 | Meaning             |
| --- | ------------ | --------------------- | ------------------- |
| 11  | ClOrdID      | 636730640278898634    | Client's order ID   |
| 15  | Currency     | USD                   | Currency            |
| 21  | HandlInst    | 2                     | Automated execution |
| 38  | OrderQty     | 7000                  | Quantity            |
| 40  | OrdType      | 1                     | Market order        |
| 54  | Side         | 1                     | Buy                 |
| 55  | Symbol       | MSFT                  | Instrument          |
| 60  | TransactTime | 20180920-18:14:19.492 | Transaction time    |

### Trailer (required)

| Tag | Name     | Value | Meaning                        |
| --- | -------- | ----- | ------------------------------ |
| 10  | CheckSum | 092   | Simple checksum for validation |

The checksum is calculated as: `sum of all bytes before the CheckSum field % 256`, formatted as 3 digits. BodyLength counts the bytes after the BodyLength field up to and including the SOH before `10=`.

## Key message types

FIX defines dozens of message types. These are the essential ones:

### Session messages

| MsgType | Name           | Purpose                 |
| ------- | -------------- | ----------------------- |
| A       | Logon          | Initiate session        |
| 5       | Logout         | Terminate session       |
| 0       | Heartbeat      | Keep-alive              |
| 1       | Test Request   | Verify connection       |
| 2       | Resend Request | Request missed messages |
| 4       | Sequence Reset | Reset sequence numbers  |
| 3       | Reject         | Session-level rejection |

### Application messages

| MsgType | Name                    | Purpose             |
| ------- | ----------------------- | ------------------- |
| D       | New Order Single        | Submit a new order  |
| F       | Order Cancel Request    | Cancel an order     |
| G       | Order Cancel/Replace    | Modify an order     |
| 8       | Execution Report        | Order status/fill   |
| 9       | Order Cancel Reject     | Cancel failed       |
| V       | Market Data Request     | Subscribe to quotes |
| W       | Market Data Snapshot    | Full book snapshot  |
| X       | Market Data Incremental | Book updates        |

## Session management

FIX sessions are stateful. Both sides maintain sequence numbers and can recover from failures.

### Session lifecycle

![FIX Session Lifecycle](static/fix-session-lifecycle.svg)
*Read top to bottom: both sides log on, trade and exchange heartbeats, then both log out.*

### Sequence numbers

Every message has a sequence number (tag 34). Both sides track:

- NextNumOut: the next sequence number to send
- NextNumIn: the next sequence number expected

If you receive MsgSeqNum 100 but expected 95, there's a gap. The receiver sends a Resend Request and the sender retransmits the missing messages:

![FIX Sequence Gap Detection and Recovery](static/fix-sequence-gap.svg)
*The broker sees 100 arrive when it expected 95, asks for 95 to 99 again, and the client replays them with PossDupFlag=Y.*

### Heartbeats

During idle periods, both sides send Heartbeat messages at a configured interval (typically 30 seconds). This proves the connection is alive and allows gap detection even during quiet periods.

If no Heartbeat arrives within `HeartBtInt + reasonable_delta`, the connection is considered dead.

### Message recovery

When reconnecting after a failure, both sides exchange sequence numbers and retransmit anything the other side missed:

![FIX Message Recovery on Reconnect](static/fix-message-recovery.svg)
*The acceptor spots the gap from the sequence number in the initiator's Logon and requests 145 to 149 before normal traffic resumes.*

The initiator sends a Logon with its current sequence number. The acceptor compares it against what it expects, detects the gap, and requests the missing messages. All retransmitted messages are flagged with PossDupFlag=Y so the receiver knows they're replays. That's how FIX survives network failures without losing orders.

## Important tags reference

### Order tags

| Tag | Name        | Description                         |
| --- | ----------- | ----------------------------------- |
| 1   | Account     | Trading account                     |
| 11  | ClOrdID     | Client order ID (your reference)    |
| 37  | OrderID     | Exchange order ID (their reference) |
| 38  | OrderQty    | Order quantity                      |
| 40  | OrdType     | 1=Market, 2=Limit, 3=Stop, etc.     |
| 44  | Price       | Limit price                         |
| 54  | Side        | 1=Buy, 2=Sell, 5=Short              |
| 55  | Symbol      | Instrument symbol                   |
| 59  | TimeInForce | 0=Day, 1=GTC, 3=IOC, 4=FOK          |

### Execution Report tags

| Tag | Name      | Description                                            |
| --- | --------- | ------------------------------------------------------ |
| 6   | AvgPx     | Average fill price                                     |
| 14  | CumQty    | Cumulative filled quantity                             |
| 17  | ExecID    | Execution ID                                           |
| 31  | LastPx    | Last fill price                                        |
| 32  | LastQty   | Last fill quantity                                     |
| 39  | OrdStatus | 0=New, 1=PartialFill, 2=Filled, 4=Canceled, 8=Rejected |
| 150 | ExecType  | What happened (0=New, F=Trade, 4=Canceled, etc.)       |
| 151 | LeavesQty | Remaining quantity                                     |

### Execution Report example

```text
8=FIX.4.4|9=251|35=8|34=1090|49=TESTSELL1|52=20180920-18:23:53.671|
56=TESTBUY1|6=113.35|11=636730640278898634|14=3500|15=USD|17=20636730646335310000|
21=2|31=113.35|32=3500|37=20636730646335310000|38=7000|39=1|40=1|54=1|55=MSFT|
60=20180920-18:23:53.531|150=F|151=3500|10=100|
```

This says your 7000-share MSFT order (tag 11) is partially filled (tag 39=1): 3500 shares executed at $113.35 (tags 32, 31), and 3500 shares remain (tag 151).

## User-defined tags

Tags 5000-9999 (and 20000-39999 in newer versions) are reserved for custom fields. Trading partners can agree on their own meanings:

```text
8=FIX.4.4|...|5001=INTERNAL_STRATEGY_7|5002=URGENT|...
```

That lets firms extend FIX without breaking compatibility.

## Repeating groups

Some data needs to repeat, like multiple legs of a spread order or multiple parties to a trade.

Repeating groups start with a count field, followed by the repeated fields:

```text
453=2|                    ← Number of parties (NoPartyIDs)
  448=BROKER1|447=D|452=1|  ← Party 1
  448=TRADER1|447=D|452=11| ← Party 2
```

Rules:

1. Count field comes first
2. Fields within a group must maintain consistent order
3. The first field of each instance identifies the group boundary

## FIXML: the XML alternative

FIX also has an XML format:

```xml
<FIXML>
  <Order ClOrdID="12345" Side="1" OrdTyp="2" Px="100.50">
    <Instrmt Sym="MSFT"/>
    <OrdQty Qty="1000"/>
  </Order>
</FIXML>
```

FIXML is:

- More verbose (larger messages)
- Easier to validate (XML Schema)
- Better for complex, nested structures
- Popular in post-trade processing

Tag=value remains dominant for real-time trading due to size and parsing speed.

## Practical example: Binance FIX API in Go

FIX makes more sense once you see it running. The client below connects to Binance's FIX API on testnet, subscribes to market data, and places and cancels limit orders.

We'll use [QuickFIX/Go](https://github.com/quickfixgo/quickfix), the Go port of the popular QuickFIX engine. It handles session management, heartbeats, sequencing, and TLS out of the box.

Binance exposes three FIX session types. This client uses Order Entry and Market Data:

| Session     | Host                            | Port |
| ----------- | ------------------------------- | ---- |
| Order Entry | `fix-oe.testnet.binance.vision` | 9000 |
| Drop Copy   | `fix-dc.testnet.binance.vision` | 9000 |
| Market Data | `fix-md.testnet.binance.vision` | 9000 |

All of them use FIX 4.4 over TLS with `TargetCompID=SPOT` and require Ed25519 authentication.

### Authentication

Binance doesn't use the standard FIX Logon fields for auth. You sign a payload with your Ed25519 private key and stuff the signature into the Logon message.

The signature payload is five fields joined by SOH:

```text
MsgType(A) | SenderCompID | TargetCompID | MsgSeqNum | SendingTime
```

```go
package main

import (
    "crypto/ed25519"
    "encoding/base64"
    "fmt"
)

func SignLogon(senderCompID, targetCompID string,
    seqNum int, sendingTime string,
    privateKey ed25519.PrivateKey) string {

    payload := fmt.Sprintf("A\x01%s\x01%s\x01%d\x01%s",
        senderCompID, targetCompID, seqNum, sendingTime)
    sig := ed25519.Sign(privateKey, []byte(payload))
    return base64.StdEncoding.EncodeToString(sig)
}
```

The signature goes into `RawData(96)` and your API key into `Username(553)`. `SenderCompID(49)` is a session name you pick yourself. Binance limits it to 8 characters (`^[a-zA-Z0-9-_]{1,8}$`) and it must be unique across your active sessions, so the API key can't go there.

### Injecting auth into Logon

QuickFIX calls `ToAdmin()` on every outgoing admin message. We intercept Logon (MsgType=A) and inject the signature:

```go
func (app *OrderEntryApp) ToAdmin(msg *quickfix.Message,
    sessionID quickfix.SessionID) {

    msgType, _ := msg.Header.GetString(quickfix.Tag(35))
    if msgType != "A" {
        return
    }

    seqNum, _ := msg.Header.GetInt(quickfix.Tag(34))
    sendingTime, _ := msg.Header.GetString(quickfix.Tag(52))

    sig := SignLogon(sessionID.SenderCompID, sessionID.TargetCompID,
        seqNum, sendingTime, app.privateKey)

    msg.Body.SetString(quickfix.Tag(553), app.apiKey) // Username
    msg.Body.SetInt(quickfix.Tag(95), len(sig))       // RawDataLength
    msg.Body.SetString(quickfix.Tag(96), sig)         // RawData
    msg.Body.SetString(quickfix.Tag(141), "Y")        // ResetSeqNumFlag
    msg.Body.SetInt(quickfix.Tag(25035), 2)           // MessageHandling
}
```

Both the Market Data and Order Entry sessions use the same pattern. The only difference is which messages flow through `FromApp()`.

### Subscribing to market data

To get best bid/offer for a symbol, send a `MarketDataRequest(V)` with `MarketDepth=1`:

```go
func (app *MarketDataApp) SubscribeBookTicker(symbol string) error {
    msg := quickfix.NewMessage()
    msg.Header.SetString(quickfix.Tag(35), "V") // MarketDataRequest

    msg.Body.SetString(quickfix.Tag(262), "mdreq_"+symbol)
    msg.Body.SetString(quickfix.Tag(263), "1") // Subscribe
    msg.Body.SetString(quickfix.Tag(264), "1") // MarketDepth = top of book

    // Which symbol
    symbolGroup := quickfix.NewRepeatingGroup(quickfix.Tag(146),
        quickfix.GroupTemplate{quickfix.GroupElement(quickfix.Tag(55))})
    row := symbolGroup.Add()
    row.SetString(quickfix.Tag(55), symbol)
    msg.Body.SetGroup(symbolGroup)

    // Which data: bid + offer
    entryGroup := quickfix.NewRepeatingGroup(quickfix.Tag(267),
        quickfix.GroupTemplate{quickfix.GroupElement(quickfix.Tag(269))})
    entryGroup.Add().SetString(quickfix.Tag(269), "0") // Bid
    entryGroup.Add().SetString(quickfix.Tag(269), "1") // Offer
    msg.Body.SetGroup(entryGroup)

    return quickfix.SendToTarget(msg, app.sessionID)
}
```

Binance responds with a `MarketDataSnapshot(W)` and then sends each change as a `MarketDataIncrementalRefresh(X)`. To keep the example short, `FromApp()` only parses the snapshot:

```go
func (app *MarketDataApp) FromApp(msg *quickfix.Message,
    sessionID quickfix.SessionID) quickfix.MessageRejectError {

    msgType, _ := msg.Header.GetString(quickfix.Tag(35))
    if msgType == "W" {
        symbol, _ := msg.Body.GetString(quickfix.Tag(55))

        group := quickfix.NewRepeatingGroup(quickfix.Tag(268),
            quickfix.GroupTemplate{
                quickfix.GroupElement(quickfix.Tag(269)), // MDEntryType
                quickfix.GroupElement(quickfix.Tag(270)), // MDEntryPx
                quickfix.GroupElement(quickfix.Tag(271)), // MDEntrySize
            })

        if err := msg.Body.GetGroup(group); err == nil {
            for i := 0; i < group.Len(); i++ {
                entry := group.Get(i)
                entryType, _ := entry.GetString(quickfix.Tag(269))
                price, _ := entry.GetString(quickfix.Tag(270))
                size, _ := entry.GetString(quickfix.Tag(271))

                side := "BID"
                if entryType == "1" {
                    side = "ASK"
                }
                fmt.Printf("%s %s price=%s size=%s\n",
                    symbol, side, price, size)
            }
        }
    }
    return nil
}
```

### Placing orders

A limit order is a `NewOrderSingle(D)`:

```go
func (app *OrderEntryApp) PlaceLimitOrder(
    symbol, side, qty, price string) (string, error) {

    clOrdID := strconv.FormatInt(time.Now().UnixNano(), 10)

    fixSide := "1" // BUY
    if side == "sell" {
        fixSide = "2"
    }

    msg := quickfix.NewMessage()
    msg.Header.SetString(quickfix.Tag(35), "D") // NewOrderSingle

    msg.Body.SetString(quickfix.Tag(11), clOrdID) // ClOrdID
    msg.Body.SetString(quickfix.Tag(55), symbol)  // Symbol
    msg.Body.SetString(quickfix.Tag(54), fixSide) // Side
    msg.Body.SetString(quickfix.Tag(38), qty)     // OrderQty
    msg.Body.SetString(quickfix.Tag(40), "2")     // OrdType = LIMIT
    msg.Body.SetString(quickfix.Tag(44), price)   // Price
    msg.Body.SetString(quickfix.Tag(59), "1")     // TimeInForce = GTC

    return clOrdID, quickfix.SendToTarget(msg, app.sessionID)
}
```

Binance responds with `ExecutionReport(8)`. We parse a few fields to track order status:

```go
func (app *OrderEntryApp) handleExecutionReport(msg *quickfix.Message) {
    clOrdID, _ := msg.Body.GetString(quickfix.Tag(11))
    symbol, _ := msg.Body.GetString(quickfix.Tag(55))
    ordStatus, _ := msg.Body.GetString(quickfix.Tag(39))
    price, _ := msg.Body.GetString(quickfix.Tag(44))
    qty, _ := msg.Body.GetString(quickfix.Tag(38))
    leavesQty, _ := msg.Body.GetString(quickfix.Tag(151))

    status := map[string]string{
        "0": "NEW", "1": "PARTIAL", "2": "FILLED",
        "4": "CANCELED", "8": "REJECTED",
    }[ordStatus]

    fmt.Printf("ExecReport: %s qty=%s price=%s status=%s leaves=%s id=%s\n",
        symbol, qty, price, status, leavesQty, clOrdID)
}
```

### Listing open orders

Binance's FIX Order Entry session has no message for listing open orders. Its schema doesn't include `OrderMassStatusRequest(AF)` or `OrderStatusRequest(H)`. You either track state from the `ExecutionReport(8)` stream yourself or ask the REST API (`GET /api/v3/openOrders`).

### Canceling orders

```go
func (app *OrderEntryApp) CancelOrder(symbol, origClOrdID string) error {
    msg := quickfix.NewMessage()
    msg.Header.SetString(quickfix.Tag(35), "F") // OrderCancelRequest

    msg.Body.SetString(quickfix.Tag(11),
        strconv.FormatInt(time.Now().UnixNano(), 10)) // ClOrdID
    msg.Body.SetString(quickfix.Tag(41), origClOrdID) // OrigClOrdID
    msg.Body.SetString(quickfix.Tag(55), symbol)      // Symbol

    return quickfix.SendToTarget(msg, app.sessionID)
}
```

### Putting it together

The main function creates two QuickFIX initiators (one for market data, one for order entry) and starts a CLI loop:

```go
func main() {
    apiKey := os.Getenv("BINANCE_FIX_API_KEY")
    privKey, _ := LoadEd25519Key(os.Getenv("BINANCE_FIX_PRIVATE_KEY"))

    mdApp := NewMarketDataApp(apiKey, privKey)
    mdInitiator, _ := createInitiator(mdApp,
        "configs/market_data.cfg")

    oeApp := NewOrderEntryApp(apiKey, privKey)
    oeInitiator, _ := createInitiator(oeApp,
        "configs/order_entry.cfg")

    mdInitiator.Start()
    defer mdInitiator.Stop()
    oeInitiator.Start()
    defer oeInitiator.Stop()

    // Wait for both sessions to log on, then subscribe
    mdApp.SubscribeBookTicker("BTCUSDT")

    // CLI: buy 0.001 50000 | sell 0.001 60000 | cancel <id>
    scanner := bufio.NewScanner(os.Stdin)
    for scanner.Scan() {
        parts := strings.Fields(scanner.Text())
        switch parts[0] {
        case "buy", "sell":
            oeApp.PlaceLimitOrder("BTCUSDT", parts[0], parts[1], parts[2])
        case "cancel":
            oeApp.CancelOrder("BTCUSDT", parts[1])
        }
    }
}
```

QuickFIX session config (`configs/order_entry.cfg`):

```ini
[DEFAULT]
ConnectionType=initiator
HeartBtInt=30
SocketConnectHost=fix-oe.testnet.binance.vision
SocketConnectPort=9000
SocketUseSSL=Y
ResetOnLogon=Y

[SESSION]
BeginString=FIX.4.4
SenderCompID=OE1
TargetCompID=SPOT
```

Market data config is identical except the host points to `fix-md.testnet.binance.vision` and `SenderCompID` is a different name (for example `MD1`).

To run: generate an Ed25519 API key on [Binance Testnet](https://testnet.binance.vision/), set `BINANCE_FIX_API_KEY` and `BINANCE_FIX_PRIVATE_KEY` (base64-encoded 32-byte seed), and go.

## Testing and debugging

### FIX log format

For readability, replace SOH with `|`:

```bash
# Convert FIX logs for viewing
sed 's/\x01/|/g' fix.log
```

### FIX analyzers

- FIX Antenna Log Viewer: GUI for analyzing FIX logs
- Wireshark: has a FIX protocol dissector
- fixspec.com: online FIX message decoder

### Simulators

For testing without a real exchange:

- QuickFIX Executor: example acceptor that fills every order it receives
- fix-simple-server: minimal FIX acceptor for testing
- FIXimulator: full-featured exchange simulator

## Beyond FIX: related protocols

A few related standards are worth knowing:

FAST (FIX Adapted for STreaming) is a binary encoding from FIX Trading Community, used mostly for market data. It compresses messages to save bandwidth.

SBE (Simple Binary Encoding) is a newer binary format, also from FIX Trading Community, used by CME and Binance. It uses fixed field offsets, so decoding is cheaper than with FAST.

FpML (Financial products Markup Language) is an XML-based protocol for OTC derivatives. It comes from ISDA and is a separate standard from FIX.

## References

### Official documentation

- [FIX Trading Community](https://www.fixtrading.org/) - Official FIX specifications
- [FIX Beginners Guide](https://www.fixtrading.org/beginners-resources/) - Official learning resources
- [OnixS FIX Dictionary](https://www.onixs.biz/fix-dictionary.html) - Complete tag reference
- [FIX Protocol Wikipedia](https://en.wikipedia.org/wiki/Financial_Information_eXchange)

### Tutorials & articles

- [FIXSIM Tutorial](https://www.fixsim.com/fix-protocol-tutorial) - Comprehensive FIX tutorial
- [Habr: FIX Protocol (RU)](https://habr.com/ru/companies/iticapital/articles/242789/) - Russian introduction
- [Habr: Trading with FIX (RU)](https://habr.com/ru/articles/503916/) - Practical setup guide
- [Habr: FAST Protocol (RU)](https://habr.com/ru/articles/827330/) - FIX streaming extension
- [FIX Message Samples](https://www.fixsim.com/sample-fix-messages) - Example messages
