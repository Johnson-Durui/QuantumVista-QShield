export const SAMPLE_PORTFOLIO_CSV = `symbol,expected_return,volatility
NVDA,0.24,0.34
MSFT,0.16,0.21
AAPL,0.14,0.20
TSM,0.19,0.28
GLD,0.08,0.12
TLT,0.05,0.11`;

export const SAMPLE_PORTFOLIO_JSON = JSON.stringify(
  [
    { symbol: "NVDA", expected_return: 0.24, volatility: 0.34 },
    { symbol: "MSFT", expected_return: 0.16, volatility: 0.21 },
    { symbol: "AAPL", expected_return: 0.14, volatility: 0.2 },
    { symbol: "TSM", expected_return: 0.19, volatility: 0.28 },
    { symbol: "GLD", expected_return: 0.08, volatility: 0.12 },
    { symbol: "TLT", expected_return: 0.05, volatility: 0.11 },
  ],
  null,
  2
);

export const SAMPLE_VRP_CSV = `id,x,y,demand
DEPOT,0,0,0
SH_EAST,3.2,4.1,3
SH_NORTH,-2.8,4.6,2
SH_WEST,-4.4,-1.2,4
SH_SOUTH,1.5,-3.9,3
SH_PORT,5.4,0.8,2`;

export const SAMPLE_VRP_JSON = JSON.stringify(
  [
    { id: "DEPOT", x: 0, y: 0, demand: 0 },
    { id: "SH_EAST", x: 3.2, y: 4.1, demand: 3 },
    { id: "SH_NORTH", x: -2.8, y: 4.6, demand: 2 },
    { id: "SH_WEST", x: -4.4, y: -1.2, demand: 4 },
    { id: "SH_SOUTH", x: 1.5, y: -3.9, demand: 3 },
    { id: "SH_PORT", x: 5.4, y: 0.8, demand: 2 },
  ],
  null,
  2
);

export const SAMPLE_MAXCUT_CSV = `u,v,weight
CORE_A,EDGE_1,3.6
CORE_A,EDGE_2,2.9
EDGE_1,EDGE_3,4.2
EDGE_2,EDGE_3,1.8
EDGE_2,EDGE_4,3.4
EDGE_3,EDGE_5,2.7
EDGE_4,EDGE_5,4.0
CORE_A,EDGE_4,2.2`;

export const SAMPLE_MAXCUT_JSON = JSON.stringify(
  [
    { u: "CORE_A", v: "EDGE_1", weight: 3.6 },
    { u: "CORE_A", v: "EDGE_2", weight: 2.9 },
    { u: "EDGE_1", v: "EDGE_3", weight: 4.2 },
    { u: "EDGE_2", v: "EDGE_3", weight: 1.8 },
    { u: "EDGE_2", v: "EDGE_4", weight: 3.4 },
    { u: "EDGE_3", v: "EDGE_5", weight: 2.7 },
    { u: "EDGE_4", v: "EDGE_5", weight: 4.0 },
    { u: "CORE_A", v: "EDGE_4", weight: 2.2 },
  ],
  null,
  2
);
