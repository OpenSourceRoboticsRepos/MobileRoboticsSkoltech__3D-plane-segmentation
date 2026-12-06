// Force-included (-include) when building the PCL_* and TAMS mains: they use unqualified
// `ofstream`, which compiled only because the from-source PCL 1.12.1 image leaked
// `using namespace std` / <fstream> through its headers. Ubuntu's PCL 1.12.1 does not.
#pragma once
#include <cmath>
#include <fstream>
using std::ofstream;
