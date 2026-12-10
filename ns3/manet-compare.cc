/*
 * manet-compare.cc  --  Project 3: AODV vs OLSR vs DSDV in ns-3 (ns-3.48)
 *
 *
 * Outputs (in --outDir, which must exist):
 *   <tag>_tx.csv        one line per data packet sent      (flow, seq, t_tx, bytes)
 *   <tag>_rx.csv        one line per data packet received  (flow, seq, t_tx, t_rx, delay_ms, bytes)
 *   <tag>_ctrl.csv      one line per routing control packet transmitted (t, node, port, bytes)
 *   <tag>_flows.csv     the random source/sink pairs of this run
 *   <tag>_flowmon.xml   raw FlowMonitor output
 *   <tag>_flowmon.csv   FlowMonitor per-flow stats (data flows only)
 *   <tag>_summary.csv   one line with totals and the wall-clock time of the run
 *   <tag>_hops.csv      one line per data packet delivered at the IP layer of its destination
 *                       (flow, seq, t_tx, t_rx, ttl, hops); hops = DefaultTtl + 1 - ttl
 *   <tag>_pos.csv       node positions (t, node, x, y): once at t = 0 for a static run,
 *                       every --posInterval seconds for a mobile run
 *   <tag>_energy.csv    only with --energy=phy|model: cumulative radio energy per node
 *                       (t, node, energy_J), every 10 s and at the end of the run
 *
 * Traffic (--traffic): cbr   = pktRate packets/s per flow for the whole run (core matrix);
 *                      burst = Extension C: burstRate packets/s for burstOn s every burstPeriod s,
 *                              first burst at the random start time of the flow.
 * Energy  (--energy):  Extension B.
 *   model = ns-3 energy module: BasicEnergySource + WifiRadioEnergyModel on every node.
 *           Use only for short validation runs: on every PHY state change the model cancels
 *           and re-schedules its "switch to off" event at the battery-depletion time (far after
 *           the end of the run); cancelled events stay in the scheduler until their time, so
 *           memory grows with the number of state changes (50 nodes, 60 s: 190 MB vs 56 MB).
 *   phy   = the same computation from the WifiPhyStateHelper "State" trace:
 *           E = V * sum(I_state * duration), same currents as WifiRadioEnergyModel
 *           (idle 0.273 A, CCA busy 0.273 A, Tx 0.380 A, Rx 0.313 A, switching 0.273 A,
 *           sleep 0.033 A, V = 3 V). Constant memory; validated against `model`.
 * Neither option changes the random streams: with the defaults (cbr, energy none) the output
 * is identical to the core matrix.
 *
 * tag = <protocol>_n<nodes>_s<speed>_r<run>
 */

#include "ns3/aodv-module.h"
#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/dsdv-module.h"
#include "ns3/energy-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/network-module.h"
#include "ns3/olsr-module.h"
#include "ns3/wifi-module.h"
#include "ns3/wifi-radio-energy-model-helper.h"

#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE("ManetCompare");

namespace
{
// UDP ports used by the ns-3 routing protocol implementations
const uint16_t AODV_PORT = 654;
const uint16_t OLSR_PORT = 698;
const uint16_t DSDV_PORT = 269;
// data flow i uses port DATA_PORT_BASE + i
const uint16_t DATA_PORT_BASE = 9000;

std::ofstream g_txLog;
std::ofstream g_rxLog;
std::ofstream g_ctrlLog;
std::ofstream g_hopLog;
std::ofstream g_posLog;

uint32_t g_nFlows = 10;      // data ports are DATA_PORT_BASE .. DATA_PORT_BASE + g_nFlows - 1
uint32_t g_defaultTtl = 64;  // TTL set by the source (Ipv4L3Protocol::DefaultTtl)

uint64_t g_appTx = 0;
uint64_t g_appRx = 0;
uint64_t g_ctrlPkts = 0;
uint64_t g_ctrlBytes = 0;
uint64_t g_srcDrops = 0;

std::ofstream g_energyLog;
std::string g_energyMode = "none";               // none | model | phy
energy::DeviceEnergyModelContainer g_radioModels; // --energy=model: one WifiRadioEnergyModel per node

// --energy=phy: radio energy from the PHY state trace, with the WifiRadioEnergyModel defaults
const double E_VOLTAGE = 3.0; // V, BasicEnergySupplyVoltageV
std::vector<double> g_phyEnergyJ;          // energy of the completed state periods, per node
std::vector<Time> g_phyLastEnd;            // end of the last reported period, per node
std::vector<Ptr<WifiPhy>> g_phys;          // PHY of each node, to read the current state

double StateCurrentA(WifiPhyState s)
{
    switch (s)
    {
    case WifiPhyState::IDLE:
        return 0.273;
    case WifiPhyState::CCA_BUSY:
        return 0.273;
    case WifiPhyState::TX:
        return 0.380;
    case WifiPhyState::RX:
        return 0.313;
    case WifiPhyState::SWITCHING:
        return 0.273;
    case WifiPhyState::SLEEP:
        return 0.033;
    default:
        return 0.0; // OFF
    }
}

// WifiPhyStateHelper "State": one call per state period (TX is reported when it starts)
void PhyState(uint32_t node, Time start, Time duration, WifiPhyState state)
{
    g_phyEnergyJ[node] += E_VOLTAGE * StateCurrentA(state) * duration.GetSeconds();
    g_phyLastEnd[node] = Max(g_phyLastEnd[node], start + duration);
}

// Cumulative radio energy of one node at the current time
double NodeEnergyJ(uint32_t i)
{
    if (g_energyMode == "model")
    {
        return g_radioModels.Get(i)->GetTotalEnergyConsumption();
    }
    // completed periods + the running one (not reported yet) in the current state
    double e = g_phyEnergyJ[i];
    Time open = Simulator::Now() - g_phyLastEnd[i];
    if (open.IsStrictlyPositive())
    {
        e += E_VOLTAGE * StateCurrentA(g_phys[i]->GetState()->GetState()) * open.GetSeconds();
    }
    return e;
}

// Send one data packet now: header with seq + send time, logged in _tx.csv.
void SendOne(uint32_t flowId, Ptr<Socket> sock, uint32_t seq, uint32_t size)
{
    SeqTsSizeHeader h; // timestamp = Simulator::Now(), set by the constructor
    h.SetSeq(seq);
    h.SetSize(size);
    Ptr<Packet> p = Create<Packet>(size - h.GetSerializedSize());
    p->AddHeader(h); // total size on the UDP layer = size bytes
    g_appTx++;
    g_txLog << flowId << ',' << seq << ',' << Simulator::Now().GetSeconds() << ',' << size
            << '\n';
    if (sock->Send(p) < 0)
    {
        g_srcDrops++;
    }
}

// Constant-bit-rate sender. One packet every `interval`, whatever the routing state.
void CbrSend(uint32_t flowId, Ptr<Socket> sock, uint32_t seq, uint32_t size, Time interval, Time stop)
{
    SendOne(flowId, sock, seq, size);
    if (Simulator::Now() + interval < stop)
    {
        Simulator::Schedule(interval, &CbrSend, flowId, sock, seq + 1, size, interval, stop);
    }
}

// PacketSink received a data packet; the header carries seq and send time
void AppRx(uint32_t flowId,
      Ptr<const Packet> p,
      const Address& /*from*/,
      const Address& /*to*/,
      const SeqTsSizeHeader& h)
{
    g_appRx++;
    double delayMs = (Simulator::Now() - h.GetTs()).GetMicroSeconds() / 1000.0;
    g_rxLog << flowId << ',' << h.GetSeq() << ',' << h.GetTs().GetSeconds() << ','
            << Simulator::Now().GetSeconds() << ',' << delayMs << ',' << p->GetSize() << '\n';
}

// Every IPv4 packet transmitted by any node (originated or forwarded).
// A packet whose UDP destination port is a routing port is a control packet.
void IpTx(Ptr<const Packet> p, Ptr<Ipv4> ipv4, uint32_t /*iface*/)
{
    Ptr<Packet> copy = p->Copy();
    Ipv4Header ip;
    copy->RemoveHeader(ip);
    if (ip.GetProtocol() != UdpL4Protocol::PROT_NUMBER)
    {
        return;
    }
    UdpHeader udp;
    copy->RemoveHeader(udp);
    uint16_t port = udp.GetDestinationPort();
    if (port == AODV_PORT || port == OLSR_PORT || port == DSDV_PORT)
    {
        g_ctrlPkts++;
        g_ctrlBytes += p->GetSize();
        g_ctrlLog << Simulator::Now().GetSeconds() << ',' << ipv4->GetObject<Node>()->GetId()
                  << ',' << port << ',' << p->GetSize() << '\n';
    }
}

// IPv4 LocalDeliver at the destination: the packet has lost its IP header and starts with UDP.
// Every forwarding node decrements the TTL by one, so hops = DefaultTtl + 1 - TTL
// (1 hop = direct neighbour). The SeqTsSizeHeader gives flow, seq and send time, so the
// line can be joined with _rx.csv and filtered by the same warm-up rule.
void IpLocalDeliver(const Ipv4Header& ip, Ptr<const Packet> p, uint32_t /*iface*/)
{
    if (ip.GetProtocol() != UdpL4Protocol::PROT_NUMBER)
    {
        return;
    }
    Ptr<Packet> copy = p->Copy();
    UdpHeader udp;
    copy->RemoveHeader(udp);
    uint16_t port = udp.GetDestinationPort();
    if (port < DATA_PORT_BASE || port >= DATA_PORT_BASE + g_nFlows)
    {
        return; // routing control or anything else
    }
    SeqTsSizeHeader h;
    copy->PeekHeader(h);
    uint32_t ttl = ip.GetTtl();
    g_hopLog << (port - DATA_PORT_BASE) << ',' << h.GetSeq() << ',' << h.GetTs().GetSeconds()
             << ',' << Simulator::Now().GetSeconds() << ',' << ttl << ','
             << (g_defaultTtl + 1 - ttl) << '\n';
}

// Cumulative radio energy of every node (Extension B).
void LogEnergy(Time interval, Time stop)
{
    for (uint32_t i = 0; i < NodeList::GetNNodes(); ++i)
    {
        g_energyLog << Simulator::Now().GetSeconds() << ',' << i << ',' << NodeEnergyJ(i) << '\n';
    }
    if (Simulator::Now() + interval < stop)
    {
        Simulator::Schedule(interval, &LogEnergy, interval, stop);
    }
}

// Positions of all nodes; used offline to check connectivity (unit-disk graph, BFS).
void LogPositions(NodeContainer nodes, Time interval, Time stop)
{
    for (uint32_t i = 0; i < nodes.GetN(); ++i)
    {
        Vector v = nodes.Get(i)->GetObject<MobilityModel>()->GetPosition();
        g_posLog << Simulator::Now().GetSeconds() << ',' << i << ',' << v.x << ',' << v.y << '\n';
    }
    if (interval.IsStrictlyPositive() && Simulator::Now() + interval <= stop)
    {
        Simulator::Schedule(interval, &LogPositions, nodes, interval, stop);
    }
}
} // namespace

int main(int argc, char* argv[])
{
    // ---------------- parameters (defaults = scenario defaults of the guidelines)
    std::string protocol = "aodv";
    uint32_t nNodes = 50;
    double speed = 0.0;       // m/s, 0 = static
    uint32_t run = 1;         // RngRun = seed index of the matrix
    double totalTime = 200.0; // simulated seconds
    uint32_t nFlows = 10;
    uint32_t pktSize = 128;   // bytes
    double pktRate = 2.0;     // packets/s per flow
    double area = 500.0;      // m
    double range = 100.0;     // m
    double pause = 2.0;       // s
    double posInterval = 1.0; // s, position log period for mobile runs
    std::string traffic = "cbr";
    double burstRate = 10.0;   // packets/s per flow during a burst (Extension C)
    double burstOn = 3.0;      // s, burst duration
    double burstPeriod = 30.0; // s, one burst every burstPeriod
    std::string energyMode = "none"; // Extension B: none | phy | model
    double initialEnergy = 1e4; // J per node: large enough that no node runs out in 200 s
    std::string outDir = "results";

    CommandLine cmd(__FILE__);
    cmd.AddValue("protocol", "aodv | olsr | dsdv", protocol);
    cmd.AddValue("nodes", "number of nodes", nNodes);
    cmd.AddValue("speed", "RandomWaypoint speed in m/s (0 = static)", speed);
    cmd.AddValue("run", "RngRun number (seed index)", run);
    cmd.AddValue("time", "simulated time in s", totalTime);
    cmd.AddValue("pause", "RandomWaypoint pause time in s", pause);
    cmd.AddValue("flows", "number of CBR flows", nFlows);
    cmd.AddValue("pktSize", "packet size in bytes", pktSize);
    cmd.AddValue("pktRate", "packets per second per flow", pktRate);
    cmd.AddValue("range", "radio range in m", range);
    cmd.AddValue("outDir", "output directory (must exist)", outDir);
    cmd.AddValue("posInterval", "position log period in s for mobile runs", posInterval);
    cmd.AddValue("traffic", "cbr | burst", traffic);
    cmd.AddValue("burstRate", "packets/s per flow during a burst", burstRate);
    cmd.AddValue("burstOn", "burst duration in s", burstOn);
    cmd.AddValue("burstPeriod", "time between burst starts in s", burstPeriod);
    cmd.AddValue("energy", "radio energy (Extension B): none | phy | model", energyMode);
    cmd.AddValue("initialEnergy", "initial energy per node in J", initialEnergy);
    cmd.Parse(argc, argv);
    g_nFlows = nFlows;
    if (traffic != "cbr" && traffic != "burst")
    {
        NS_FATAL_ERROR("unknown traffic: " << traffic << " (use cbr or burst)");
    }
    if (energyMode != "none" && energyMode != "phy" && energyMode != "model")
    {
        NS_FATAL_ERROR("unknown energy mode: " << energyMode << " (use none, phy or model)");
    }
    g_energyMode = energyMode;
    const bool useEnergy = energyMode != "none";

    if(pause < 0.0)
    {
        NS_FATAL_ERROR("pause time must be >= 0");
    }

    auto wallStart = std::chrono::steady_clock::now();

    RngSeedManager::SetSeed(12345);
    RngSeedManager::SetRun(run);

    std::ostringstream tag;
    tag << protocol << "_n" << nNodes << "_s" << speed << "_r" << run;
    std::string base = outDir + "/" + tag.str();

    g_txLog.open(base + "_tx.csv");
    g_rxLog.open(base + "_rx.csv");
    g_ctrlLog.open(base + "_ctrl.csv");
    g_hopLog.open(base + "_hops.csv");
    g_posLog.open(base + "_pos.csv");
    if (!g_txLog || !g_rxLog || !g_ctrlLog || !g_hopLog || !g_posLog)
    {
        NS_FATAL_ERROR("cannot write to " << outDir << " (does the directory exist?)");
    }
    g_txLog << "flow,seq,t_tx,bytes\n";
    g_rxLog << "flow,seq,t_tx,t_rx,delay_ms,bytes\n";
    g_ctrlLog << "t,node,port,bytes\n";
    g_hopLog << "flow,seq,t_tx,t_rx,ttl,hops\n";
    g_posLog << "t,node,x,y\n";


    // ---------------- nodes
    NodeContainer nodes;
    nodes.Create(nNodes);

    // ---------------- Wi-Fi: 802.11g ad-hoc, fixed 6 Mbps, hard range
    WifiHelper wifi;
    wifi.SetStandard(WIFI_STANDARD_80211g);
    wifi.SetRemoteStationManager("ns3::ConstantRateWifiManager",
                                 "DataMode", StringValue("ErpOfdmRate6Mbps"),
                                 "ControlMode", StringValue("ErpOfdmRate6Mbps"));

    YansWifiChannelHelper channel;
    channel.SetPropagationDelay("ns3::ConstantSpeedPropagationDelayModel");
    channel.AddPropagationLoss("ns3::RangePropagationLossModel", "MaxRange", DoubleValue(range));

    YansWifiPhyHelper phy;
    phy.SetChannel(channel.Create());

    WifiMacHelper mac;
    mac.SetType("ns3::AdhocWifiMac");

    NetDeviceContainer devices = wifi.Install(phy, mac, nodes);
    wifi.AssignStreams(devices, 100000);

    // ---------------- mobility
    std::ostringstream xy;
    xy << "ns3::UniformRandomVariable[Min=0.0|Max=" << area << "]";
    ObjectFactory posFactory;
    posFactory.SetTypeId("ns3::RandomRectanglePositionAllocator");
    posFactory.Set("X", StringValue(xy.str()));
    posFactory.Set("Y", StringValue(xy.str()));
    Ptr<PositionAllocator> posAlloc = posFactory.Create()->GetObject<PositionAllocator>();
    posAlloc->AssignStreams(200000);

    MobilityHelper mobility;
    mobility.SetPositionAllocator(posAlloc);
    if (speed > 0.0)
    {
        std::ostringstream sp;
        sp << "ns3::ConstantRandomVariable[Constant=" << speed << "]";
        std::ostringstream pa;
        pa << "ns3::ConstantRandomVariable[Constant=" << pause << "]";
        mobility.SetMobilityModel("ns3::RandomWaypointMobilityModel",
                                  "Speed", StringValue(sp.str()),
                                  "Pause", StringValue(pa.str()),
                                  "PositionAllocator", PointerValue(posAlloc));
    }
    else
    {
        mobility.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    }
    mobility.Install(nodes);
    mobility.AssignStreams(nodes, 300000);

    // ---------------- energy (Extension B): no random variables, so the streams are unchanged
    if (energyMode == "model")
    {
        BasicEnergySourceHelper sourceHelper;
        sourceHelper.Set("BasicEnergySourceInitialEnergyJ", DoubleValue(initialEnergy));
        energy::EnergySourceContainer sources = sourceHelper.Install(nodes);
        WifiRadioEnergyModelHelper radioHelper; // ns-3 default currents, 3 V supply
        g_radioModels = radioHelper.Install(devices, sources);
    }
    else if (energyMode == "phy")
    {
        g_phyEnergyJ.assign(nNodes, 0.0);
        g_phyLastEnd.assign(nNodes, Seconds(0));
        for (uint32_t i = 0; i < nNodes; ++i)
        {
            Ptr<WifiPhy> phy = DynamicCast<WifiNetDevice>(devices.Get(i))->GetPhy();
            g_phys.push_back(phy);
            phy->GetState()->TraceConnectWithoutContext("State", MakeBoundCallback(&PhyState, i));
        }
    }
    if (useEnergy)
    {
        g_energyLog.open(base + "_energy.csv");
        g_energyLog << "t,node,energy_J\n";
        Simulator::Schedule(Seconds(0.0), &LogEnergy, Seconds(10.0), Seconds(totalTime));
    }

    // position log: static nodes once at t = 0, mobile nodes every posInterval seconds
    Simulator::Schedule(Seconds(0.0),
                        &LogPositions,
                        nodes,
                        speed > 0.0 ? Seconds(posInterval) : Seconds(0.0),
                        Seconds(totalTime));

    // ---------------- routing + IP stack
    InternetStackHelper internet;
    AodvHelper aodv;
    OlsrHelper olsr;
    DsdvHelper dsdv;
    if (protocol == "aodv")
    {
        internet.SetRoutingHelper(aodv);
    }
    else if (protocol == "olsr")
    {
        internet.SetRoutingHelper(olsr);
    }
    else if (protocol == "dsdv")
    {
        internet.SetRoutingHelper(dsdv);
    }
    else
    {
        NS_FATAL_ERROR("unknown protocol: " << protocol << " (use aodv, olsr or dsdv)");
    }
    internet.Install(nodes);

    Ipv4AddressHelper addr;
    addr.SetBase("10.0.0.0", "255.255.0.0");
    Ipv4InterfaceContainer ifaces = addr.Assign(devices);

    // ---------------- traffic: nFlows CBR/UDP flows between random pairs
    Ptr<UniformRandomVariable> pick = CreateObject<UniformRandomVariable>();
    pick->SetStream(400000);
    Ptr<UniformRandomVariable> startRv = CreateObject<UniformRandomVariable>();
    startRv->SetStream(400001);

    Time interval = Seconds(1.0 / pktRate); // 0.5 s for 2 packets/s
    Time stop = Seconds(totalTime - 1.0);   // last second left for packets in flight

    std::ofstream flowsLog(base + "_flows.csv");
    flowsLog << "flow,src,dst,start\n";

    for (uint32_t i = 0; i < nFlows; ++i)
    {
        uint32_t src = pick->GetInteger(0, nNodes - 1);
        uint32_t dst = pick->GetInteger(0, nNodes - 1);
        while (dst == src)
        {
            dst = pick->GetInteger(0, nNodes - 1);
        }
        uint16_t port = DATA_PORT_BASE + i;

        PacketSinkHelper sinkH("ns3::UdpSocketFactory",
                               InetSocketAddress(Ipv4Address::GetAny(), port));
        sinkH.SetAttribute("EnableSeqTsSizeHeader", BooleanValue(true));
        ApplicationContainer s = sinkH.Install(nodes.Get(dst));
        s.Get(0)->TraceConnectWithoutContext("RxWithSeqTsSize", MakeBoundCallback(&AppRx, i));
        s.Start(Seconds(0.0));
        s.Stop(Seconds(totalTime));

        Ptr<Socket> sock = Socket::CreateSocket(nodes.Get(src), UdpSocketFactory::GetTypeId());
        sock->Bind();
        sock->Connect(InetSocketAddress(ifaces.GetAddress(dst), port));
        double start = startRv->GetValue(1.0, 2.0); // random start: flows not synchronized
        if (traffic == "cbr")
        {
            Simulator::Schedule(Seconds(start), &CbrSend, i, sock, 0u, pktSize, interval, stop);
        }
        else
        {
            // bursts: burstRate packets/s for burstOn s, every burstPeriod s, until `stop`
            uint32_t perBurst = static_cast<uint32_t>(std::lround(burstRate * burstOn));
            uint32_t seq = 0;
            for (double b = start; b < stop.GetSeconds(); b += burstPeriod)
            {
                for (uint32_t j = 0; j < perBurst; ++j)
                {
                    double t = b + j / burstRate;
                    if (t >= stop.GetSeconds())
                    {
                        break;
                    }
                    Simulator::Schedule(Seconds(t), &SendOne, i, sock, seq++, pktSize);
                }
            }
        }

        flowsLog << i << ',' << src << ',' << dst << ',' << start << '\n';
    }
    flowsLog.close();

    // ---------------- control overhead: IPv4 Tx on all nodes
    Config::ConnectWithoutContext("/NodeList/*/$ns3::Ipv4L3Protocol/Tx", MakeCallback(&IpTx));

    // ---------------- hop count: TTL of data packets at their destination
    UintegerValue ttlValue;
    nodes.Get(0)->GetObject<Ipv4L3Protocol>()->GetAttribute("DefaultTtl", ttlValue);
    g_defaultTtl = ttlValue.Get();
    Config::ConnectWithoutContext("/NodeList/*/$ns3::Ipv4L3Protocol/LocalDeliver",
                                  MakeCallback(&IpLocalDeliver));

    // ---------------- FlowMonitor
    FlowMonitorHelper fmHelper;
    Ptr<FlowMonitor> monitor = fmHelper.InstallAll();

    // ---------------- run
    Simulator::Stop(Seconds(totalTime));
    Simulator::Run();

    // ---------------- FlowMonitor: XML (raw) + CSV (data flows only)
    if (useEnergy)
    {
        // final values at t = totalTime (events at exactly totalTime are not executed)
        for (uint32_t i = 0; i < nNodes; ++i)
        {
            g_energyLog << Simulator::Now().GetSeconds() << ',' << i << ',' << NodeEnergyJ(i)
                        << '\n';
        }
        g_energyLog.close();
    }

    monitor->CheckForLostPackets();
    monitor->SerializeToXmlFile(base + "_flowmon.xml", false, false);
    Ptr<Ipv4FlowClassifier> classifier = DynamicCast<Ipv4FlowClassifier>(fmHelper.GetClassifier());
    std::ofstream fm(base + "_flowmon.csv");
    fm << "flowId,src,dst,dstPort,txPackets,rxPackets,lostPackets,delaySum_ms,jitterSum_ms,"
          "timesForwarded,avgHops\n";
    for (const auto& [id, st] : monitor->GetFlowStats())
    {
        Ipv4FlowClassifier::FiveTuple t = classifier->FindFlow(id);
        if (t.destinationPort < DATA_PORT_BASE)
        {
            continue; // routing control "flows"
        }
        double hops =
            st.rxPackets ? 1.0 + static_cast<double>(st.timesForwarded) / st.rxPackets : 0.0;
        fm << id << ',' << t.sourceAddress << ',' << t.destinationAddress << ','
           << t.destinationPort << ',' << st.txPackets << ',' << st.rxPackets << ','
           << st.lostPackets << ',' << st.delaySum.GetSeconds() * 1000.0 << ','
           << st.jitterSum.GetSeconds() * 1000.0 << ',' << st.timesForwarded << ',' << hops
           << '\n';
    }
    fm.close();

    // ---------------- summary
    double wall =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - wallStart).count();
    std::ofstream sum(base + "_summary.csv");
    double energyJ = 0.0;
    for (uint32_t i = 0; useEnergy && i < nNodes; ++i)
    {
        energyJ += NodeEnergyJ(i);
    }
    sum << "protocol,nodes,speed,run,sim_time,flows,app_tx,app_rx,src_drops,ctrl_pkts,ctrl_bytes,"
           "wall_s,traffic,energy_mode,energy_J\n";
    sum << protocol << ',' << nNodes << ',' << speed << ',' << run << ',' << totalTime << ','
        << nFlows << ',' << g_appTx << ',' << g_appRx << ',' << g_srcDrops << ',' << g_ctrlPkts
        << ',' << g_ctrlBytes << ',' << wall << ',' << traffic << ',' << energyMode << ','
        << energyJ << '\n';
    sum.close();

    std::cout << tag.str() << "  tx=" << g_appTx << " rx=" << g_appRx
              << " PDR=" << (g_appTx ? 100.0 * g_appRx / g_appTx : 0.0) << "%"
              << "  srcDrops=" << g_srcDrops << "  ctrl=" << g_ctrlPkts << "  wall=" << wall << " s\n";

    Simulator::Destroy();
    g_txLog.close();
    g_rxLog.close();
    g_ctrlLog.close();
    g_hopLog.close();
    g_posLog.close();
    return 0;
}
