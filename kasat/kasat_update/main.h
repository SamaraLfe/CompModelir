#pragma once
#include <iostream>
#include <forward_list>
#include <map>
#include <set>
#include <vector>
#include <algorithm>
#include <cmath>
#include <ctime>
#include <functional>
#include <sstream>
#include <climits>
using namespace std;

namespace main {
    class Area;
    enum class MapType { Julia = 0, Ikeda = 1, Custom = 2, Projective = 3 };
    inline const int ROW = 2;
    inline const int COLUMN = 2;
    // Julia params
    inline double a = 0;
    inline double b = -0.8;
    // Ikeda params
    inline double alpha = 0.9;
    inline double beta = 0.9;
    inline double R = 1.0;
    // Custom equation params
    inline double custom_p1 = 0.0;  // First parameter
    inline double custom_p2 = 0.0;  // Second parameter
    inline double custom_p3 = 0.0;  // Third parameter
    inline double custom_p4 = 0.0;  // Fourth parameter
    inline string custom_equation_x = "x*x - y*y + p1";  // Default Julia-like
    inline string custom_equation_y = "2*x*y + p2";      // Default Julia-like
    // Projective transformation params: 3x3 matrix
    inline double projective_matrix[3][3] = {
        {1.0, 0.0, 0.0},
        {0.0, 1.0, 0.0},
        {0.0, 0.0, 1.0}
    };

    
    inline MapType currentMap = MapType::Julia;
    inline const int n = 6;
    inline const int m = 6;
    inline int MAX_ITER = 12;
    inline double xmin = -1.5;
    inline double xmax = 1.5;
    inline double ymin = -1.5;
    inline double ymax = 1.5;
    inline long long calc_max_size(int maxIter) { 
        if (currentMap == MapType::Projective) {
            // For projective space: 3 charts, each with ROW * COLUMN * 4^(maxIter-1) cells
            return 1 + 3 * ROW * COLUMN * (long long)pow(4, maxIter - 1); 
        }
        return 1 + ROW * COLUMN * (long long)pow(4, maxIter - 1); 
    }
    inline int amount = 0;

    // Invariant directions over base cells (computed from Pf on projective bundle)
    inline map<int, vector<pair<double,double>>> invariant_directions_by_area; // up to 2 unit vectors per area
    inline bool directions_computed = false;
    // Base SCC storage (Ω_i) and per-area component id
    inline vector<set<int>> base_scc_list_last;
    inline map<int,int> base_area_to_component;
    // Projective-bundle components per base component: Ω_{ik}
    inline map<int, vector<set<long long>>> omega_bundle_components; // baseCompId -> list of SCCs (node codes)
    inline map<pair<int,int>, pair<double,double>> omega_dir_at_area; // (area,k) -> averaged direction
    inline string invariance_report;
    inline int last_dir_bins_used = 12;



    class Point {
    public:
        double x, y;
        Point(double x = 0, double y = 0) {
            this->x = x;
            this->y = y;
        }

    };

    // Math expression evaluator for custom equations: +, -, *, /, parentheses,
    // variables (x, y, p1..p4) and functions (sin, cos, exp, log). No power operator.
    inline double evaluate_expression(const string& expr, double x, double y, double p1, double p2, double p3, double p4) {
        struct ExprParser {
            const string& s;
            size_t i {0};
            double x, y, p1, p2, p3, p4;

            ExprParser(const string& s, double x, double y, double p1, double p2, double p3, double p4)
                : s(s), x(x), y(y), p1(p1), p2(p2), p3(p3), p4(p4) {}

            void skipSpaces() {
                while (i < s.size() && isspace(static_cast<unsigned char>(s[i]))) ++i;
            }

            bool consume(char c) {
                skipSpaces();
                if (i < s.size() && s[i] == c) { ++i; return true; }
                return false;
            }

            string parseIdentifier() {
                skipSpaces();
                size_t start = i;
                while (i < s.size() && (isalpha(static_cast<unsigned char>(s[i])) || isdigit(static_cast<unsigned char>(s[i])) || s[i]=='_')) ++i;
                return s.substr(start, i - start);
            }

            double parseNumber() {
                skipSpaces();
                size_t start = i;
                // number: optional sign handled by caller (unary +/-)
                while (i < s.size() && (isdigit(static_cast<unsigned char>(s[i])) || s[i]=='.')) ++i;
                // allow scientific notation
                if (i < s.size() && (s[i]=='e' || s[i]=='E')) {
                    ++i;
                    if (i < s.size() && (s[i]=='+' || s[i]=='-')) ++i;
                    while (i < s.size() && isdigit(static_cast<unsigned char>(s[i]))) ++i;
                }
                double v = 0.0;
                try {
                    v = stod(s.substr(start, i - start));
                } catch (...) { v = 0.0; }
                return v;
            }

            double parsePrimary() {
                skipSpaces();
                if (consume('(')) {
                    double v = parseExpression();
                    consume(')');
                    return v;
                }
                if (i < s.size() && (isdigit(static_cast<unsigned char>(s[i])) || s[i]=='.')) {
                    return parseNumber();
                }
                // identifier: variable or function
                string id = parseIdentifier();
                if (id.empty()) return 0.0;
                // functions
                if (id == "sin" || id == "cos" || id == "exp" || id == "log") {
                    consume('(');
                    double arg = parseExpression();
                    consume(')');
                    if (id == "sin") return sin(arg);
                    if (id == "cos") return cos(arg);
                    if (id == "exp") return exp(arg);
                    return log(arg);
                }
                // variables
                if (id == "x") return x;
                if (id == "y") return y;
                if (id == "p1") return p1;
                if (id == "p2") return p2;
                if (id == "p3") return p3;
                if (id == "p4") return p4;
                return 0.0;
            }

            double parseUnary() {
                skipSpaces();
                if (consume('+')) return parseUnary();
                if (consume('-')) return -parseUnary();
                return parsePrimary();
            }

            double parseTerm() {
                double v = parseUnary();
                while (true) {
                    skipSpaces();
                    if (consume('*')) {
                        v *= parseUnary();
                    } else if (consume('/')) {
                        double d = parseUnary();
                        v /= d;
                    } else {
                        break;
                    }
                }
                return v;
            }

            double parseExpression() {
                double v = parseTerm();
                while (true) {
                    skipSpaces();
                    if (consume('+')) {
                        v += parseTerm();
                    } else if (consume('-')) {
                        v -= parseTerm();
                    } else {
                        break;
                    }
                }
                return v;
            }
        };

        ExprParser p(expr, x, y, p1, p2, p3, p4);
        return p.parseExpression();
    }

    // Projective space functions
    // Apply 3x3 matrix to 3D vector
    inline void multiply_matrix_vector(const double A[3][3], const double v[3], double result[3]) {
        for (int i = 0; i < 3; i++) {
            result[i] = 0.0;
            for (int j = 0; j < 3; j++) {
                result[i] += A[i][j] * v[j];
            }
        }
    }

    
    // Find chart based on maximum absolute coordinate
    // Returns chart number (1, 2, or 3) and stores normalized coordinates in result
    inline int find_chart(const double v[3], double result[2]) {
        double abs_x = fabs(v[0]);
        double abs_y = fabs(v[1]);
        double abs_z = fabs(v[2]);
        
        double max_abs = max({abs_x, abs_y, abs_z});
        if (max_abs < 1e-15) {
            // Zero vector - default to chart 1
            result[0] = 0.0;
            result[1] = 0.0;
            return 1;
        }
        
        if (abs_x >= abs_y && abs_x >= abs_z) {
            // Chart 1: x = 1, coordinates (y/x, z/x)
            result[0] = v[1] / v[0];
            result[1] = v[2] / v[0];
            return 1;
        } else if (abs_y >= abs_z) {
            // Chart 2: y = 1, coordinates (x/y, z/y)
            result[0] = v[0] / v[1];
            result[1] = v[2] / v[1];
            return 2;
        } else {
            // Chart 3: z = 1, coordinates (x/z, y/z)
            result[0] = v[0] / v[2];
            result[1] = v[1] / v[2];
            return 3;
        }
    }
    
    // Apply projective transformation based on reference implementation
    // Chart 1: x=1, coordinates are (y, z) where y in [-1,1] horizontal, z in [1,-1] vertical (top to bottom)
    // Chart 2: y=1, coordinates are (x, z) where x in [-1,1] horizontal, z in [1,-1] vertical
    // Chart 3: z=1, coordinates are (x, y) where x in [-1,1] horizontal, y in [1,-1] vertical
    inline pair<int, Point> projective_transform(int chart, double coord1, double coord2) {
        double x_next, y_next, z_next;
        
        if (chart == 1) {
            // Chart 1: (1, y, z) where coord1=y, coord2=z
            x_next = projective_matrix[0][0] + coord1 * projective_matrix[0][1] + coord2 * projective_matrix[0][2];
            y_next = projective_matrix[1][0] + coord1 * projective_matrix[1][1] + coord2 * projective_matrix[1][2];
            z_next = projective_matrix[2][0] + coord1 * projective_matrix[2][1] + coord2 * projective_matrix[2][2];
        } else if (chart == 2) {
            // Chart 2: (x, 1, z) where coord1=x, coord2=z
            x_next = coord1 * projective_matrix[0][0] + projective_matrix[0][1] + coord2 * projective_matrix[0][2];
            y_next = coord1 * projective_matrix[1][0] + projective_matrix[1][1] + coord2 * projective_matrix[1][2];
            z_next = coord1 * projective_matrix[2][0] + projective_matrix[2][1] + coord2 * projective_matrix[2][2];
        } else { // chart == 3
            // Chart 3: (x, y, 1) where coord1=x, coord2=y
            x_next = coord1 * projective_matrix[0][0] + coord2 * projective_matrix[0][1] + projective_matrix[0][2];
            y_next = coord1 * projective_matrix[1][0] + coord2 * projective_matrix[1][1] + projective_matrix[1][2];
            z_next = coord1 * projective_matrix[2][0] + coord2 * projective_matrix[2][1] + projective_matrix[2][2];
        }
        
        // Find new chart based on maximum absolute coordinate
        double abs_x = fabs(x_next);
        double abs_y = fabs(y_next);
        double abs_z = fabs(z_next);
        
        if (abs_x >= abs_y && abs_x >= abs_z) {
            // Chart 1: (1, y/x, z/x)
            return {1, Point(y_next / x_next, z_next / x_next)};
        } else if (abs_y >= abs_z) {
            // Chart 2: (x/y, 1, z/y)
            return {2, Point(x_next / y_next, z_next / y_next)};
        } else {
            // Chart 3: (x/z, y/z, 1)
            return {3, Point(x_next / z_next, y_next / z_next)};
        }
    }

    inline Point display_point(Point p) {
        if (currentMap == MapType::Julia) {
            return Point(p.x * p.x - p.y * p.y + a, 2 * p.x * p.y + b);
        } else if (currentMap == MapType::Ikeda) {
            double t = 0.4 - 6.0 / (1.0 + p.x * p.x + p.y * p.y);
            double ct = cos(t);
            double st = sin(t);
            double xn1 = R + alpha * (p.x * ct - p.y * st);
            double yn1 = beta * (p.x * st + p.y * ct);
            return Point(xn1, yn1);
        } else if (currentMap == MapType::Projective) {
            // For projective maps, we need chart information, so this function
            // should not be used directly. Use projective_transform instead.
            // Default behavior: assume chart 1, coordinates are (y, z)
            auto result = projective_transform(1, p.x, p.y);
            return result.second;
        } else { // Custom
            double x_new = evaluate_expression(custom_equation_x, p.x, p.y, custom_p1, custom_p2, custom_p3, custom_p4);
            double y_new = evaluate_expression(custom_equation_y, p.x, p.y, custom_p1, custom_p2, custom_p3, custom_p4);
            // Debug output (can be removed in production)
            if (amount < 10) { // Only print first few iterations
                cout << "Custom: (" << p.x << "," << p.y << ") -> (" << x_new << "," << y_new << ")" << endl;
            }
            return Point(x_new, y_new);
        }
    }

    // Jacobian Df for current map at (x,y). Fills 2x2 matrix J.
    inline void jacobian_at(double x, double y, double J[2][2]) {
        if (currentMap == MapType::Julia || currentMap == MapType::Custom) {
            // Julia: (x^2 - y^2 + a, 2xy + b)
            J[0][0] = 2.0 * x;  J[0][1] = -2.0 * y;
            J[1][0] = 2.0 * y;  J[1][1] = 2.0 * x;
        } else if (currentMap == MapType::Ikeda) {
            double r2 = x*x + y*y;
            double t = 0.4 - 6.0 / (1.0 + r2);
            double ct = cos(t), st = sin(t);
            double denom = (1.0 + r2); denom *= denom;
            double tx = 12.0 * x / denom;
            double ty = 12.0 * y / denom;
            // g1 = x ct - y st; g2 = x st + y ct
            double g1x = ct - tx * (x * st + y * ct);
            double g1y = -st - ty * (x * st + y * ct);
            double g2x = st + tx * (x * ct - y * st);
            double g2y = ct + ty * (x * ct - y * st);
            J[0][0] = alpha * g1x; J[0][1] = alpha * g1y;
            J[1][0] = beta  * g2x; J[1][1] = beta  * g2y;
        } else {
            J[0][0] = 1.0; J[0][1] = 0.0; J[1][0] = 0.0; J[1][1] = 1.0;
        }
    }

    inline pair<double,double> normalize_direction(pair<double,double> v) {
        double nx = v.first, ny = v.second;
        double norm = sqrt(nx*nx + ny*ny);
        if (norm < 1e-15) return {1.0, 0.0};
        nx /= norm; ny /= norm;
        if (nx < 0) { nx = -nx; ny = -ny; }
        return {nx, ny};
    }

    // Convert unit direction to P^1 charts: returns chart 1 (alpha: v=(1,alpha)) or 2 (beta: v=(beta,1)) and coordinate
    inline pair<int,double> dir_to_chart_coord(pair<double,double> v) {
        double vx = v.first, vy = v.second;
        if (fabs(vx) >= fabs(vy)) {
            double alpha = (fabs(vx) > 1e-15) ? (vy / vx) : 0.0;
            alpha = max(-1.0, min(1.0, alpha));
            return {1, alpha};
        } else {
            double beta = (fabs(vy) > 1e-15) ? (vx / vy) : 0.0;
            beta = max(-1.0, min(1.0, beta));
            return {2, beta};
        }
    }

    inline pair<double,double> chart_coord_to_dir(int chart, double coord) {
        if (chart == 1) return normalize_direction({1.0, coord});
        return normalize_direction({coord, 1.0});
    }


    class Area {
    public:
        Point A, B;
        double hx, hy;
        int number;
        int chart;  // Chart number: 1, 2, or 3 (for projective space). 0 means not used.
    public:
        Area() : chart(0) {}
        Area(Point A, Point B, int n, int chart_num = 0) {
            this->A = A;
            this->B = B;
            this->hx = B.x - A.x;
            this->hy = A.y - B.y;
            this->number = n;
            this->chart = chart_num;
        }
    };

    inline forward_list<Area> areas(ROW * COLUMN);
    inline map<int, set<int>> graph;
    inline vector<bool> deleted;
    inline Area S;
    
    // Invariant measure data
    inline vector<double> invariant_measure;
    inline bool measure_computed = false;
    inline double measure_entropy = 0.0;
    inline double lambda_max = 0.0;
    
    // Averaging spectrum data
    inline vector<pair<double, double>> spectrum_intervals; // [λ_min, λ_max] for each SCC
    inline bool spectrum_computed = false;
    inline string custom_observable = "x*x - y*y";  // Default: φ(x,y) = x² - y²
    
    // Compute observable function φ(x,y) for a given area (at center)
    inline double compute_observable(const Area& area) {
        double center_x = (area.A.x + area.B.x) / 2.0;
        double center_y = (area.A.y + area.B.y) / 2.0;
        // Default: φ(x,y) = x² - y²
        return evaluate_expression(custom_observable, center_x, center_y, 0.0, 0.0, 0.0, 0.0);
    }
    
    // Get area by number
    inline Area* get_area_by_number(int number) {
        for (auto& area : areas) {
            if (area.number == number) {
                return &area;
            }
        }
        return nullptr;
    }
    
    // Romanovsky algorithm for finding cycle with extremal average
    class RomanovskyAlgorithm {
    public:
        // Find cycle with minimum average in a strongly connected component
        static pair<vector<int>, double> findMinCycle(
            const set<int>& scc,
            const map<int, set<int>>& graph,
            const map<int, double>& node_weights) {
            
            if (scc.empty()) return {{}, 0.0};
            if (scc.size() == 1) {
                int node = *scc.begin();
                auto it = graph.find(node);
                if (it != graph.end() && it->second.count(node)) {
                    // Self-loop
                    double weight = node_weights.count(node) ? node_weights.at(node) : 0.0;
                    return {{node}, weight};
                }
                return {{}, 0.0};
            }
            
            // Step 1: Build initial cycle by selecting minimum-weight edges
            map<int, int> best_edge;  // best_edge[i] = j such that edge i->j has minimum weight
            map<int, double> edge_weights;  // weight of edge i->j
            
            for (int i : scc) {
                auto it = graph.find(i);
                if (it == graph.end() || it->second.empty()) continue;
                
                double min_weight = 1e20;
                int best_j = -1;
                for (int j : it->second) {
                    if (scc.count(j) == 0) continue;  // Only edges within SCC
                    double w = node_weights.count(i) ? node_weights.at(i) : 0.0;
                    if (w < min_weight) {
                        min_weight = w;
                        best_j = j;
                    }
                }
                if (best_j != -1) {
                    best_edge[i] = best_j;
                    edge_weights[i] = min_weight;
                }
            }
            
            // Remove nodes with no incoming edges from best_edge
            set<int> nodes_with_incoming;
            for (const auto& p : best_edge) {
                nodes_with_incoming.insert(p.second);
            }
            
            set<int> active_nodes;
            for (int i : scc) {
                if (nodes_with_incoming.count(i) || best_edge.count(i)) {
                    active_nodes.insert(i);
                }
            }
            
            // Find cycles in the subgraph defined by best_edge
            vector<int> cycle = findCycleInSubgraph(active_nodes, best_edge);
            if (cycle.empty()) {
                // Fallback: find any cycle in SCC
                cycle = findAnyCycle(scc, graph);
            }
            
            if (cycle.empty()) return {{}, 0.0};
            
            // Step 2: Iteratively improve the cycle
            const int max_iterations = 100;
            const double epsilon = 1e-9;
            
            for (int iter = 0; iter < max_iterations; iter++) {
                // Compute current average
                double sum = 0.0;
                for (int node : cycle) {
                    sum += node_weights.count(node) ? node_weights.at(node) : 0.0;
                }
                double z = cycle.size() > 0 ? sum / cycle.size() : 0.0;
                
                // Build tree with potentials
                map<int, double> potentials;
                map<int, int> parent;
                set<int> visited;
                vector<int> queue;
                
                // Start from first node in cycle
                int root = cycle[0];
                queue.push_back(root);
                visited.insert(root);
                potentials[root] = 0.0;
                parent[root] = -1;
                
                bool improved = false;
                int improvement_source = -1, improvement_target = -1;
                
                while (!queue.empty()) {
                    int u = queue[0];
                    queue.erase(queue.begin());
                    
                    auto it = graph.find(u);
                    if (it != graph.end()) {
                        for (int v : it->second) {
                            if (scc.count(v) == 0) continue;
                            
                            double w = node_weights.count(u) ? node_weights.at(u) : 0.0;
                            double potential_v = potentials.count(v) ? potentials[v] : 1e20;
                            double new_potential = potentials[u] + w - z;
                            
                            // Check if we can improve
                            if (new_potential + epsilon < potential_v) {
                                potentials[v] = new_potential;
                                parent[v] = u;
                                
                                // Check if v is in cycle - if so, we found an improvement
                                bool v_in_cycle = false;
                                for (int c : cycle) {
                                    if (c == v) {
                                        v_in_cycle = true;
                                        break;
                                    }
                                }
                                
                                if (v_in_cycle && v != root) {
                                    // Found improvement path
                                    improved = true;
                                    improvement_source = v;
                                    improvement_target = u;
                                    break;
                                }
                                
                                if (visited.count(v) == 0) {
                                    visited.insert(v);
                                    queue.push_back(v);
                                }
                            }
                        }
                    }
                    if (improved) break;
                }
                
                if (!improved) {
                    // Check all edges for violation
                    for (int u : scc) {
                        auto it = graph.find(u);
                        if (it == graph.end()) continue;
                        for (int v : it->second) {
                            if (scc.count(v) == 0) continue;
                            double w = node_weights.count(u) ? node_weights.at(u) : 0.0;
                            double pot_u = potentials.count(u) ? potentials[u] : 1e20;
                            double pot_v = potentials.count(v) ? potentials[v] : 1e20;
                            
                            if (z + pot_v - pot_u > w + epsilon) {
                                // Violation found - reconstruct cycle through improvement
                                improved = true;
                                improvement_source = v;
                                improvement_target = u;
                                break;
                            }
                        }
                        if (improved) break;
                    }
                }
                
                if (!improved) {
                    // Optimal cycle found
                    return {cycle, z};
                }
                
                // Reconstruct new cycle
                if (improvement_source != -1 && improvement_target != -1) {
                    // Find path from improvement_source to improvement_target
                    vector<int> path;
                    int current = improvement_source;
                    while (current != -1 && current != improvement_target) {
                        path.push_back(current);
                        current = parent.count(current) ? parent[current] : -1;
                        if (current == improvement_source) break;  // Cycle detected
                    }
                    if (current == improvement_target) {
                        path.push_back(improvement_target);
                        // Find intersection with old cycle and construct new cycle
                        cycle = reconstructCycle(cycle, path, improvement_source);
                    }
                }
            }
            
            // Return best cycle found
            double sum = 0.0;
            for (int node : cycle) {
                sum += node_weights.count(node) ? node_weights.at(node) : 0.0;
            }
            double z = cycle.size() > 0 ? sum / cycle.size() : 0.0;
            return {cycle, z};
        }
        
        // Find cycle with maximum average (similar to min, but with opposite comparisons)
        static pair<vector<int>, double> findMaxCycle(
            const set<int>& scc,
            const map<int, set<int>>& graph,
            const map<int, double>& node_weights) {
            
            if (scc.empty()) return {{}, 0.0};
            if (scc.size() == 1) {
                int node = *scc.begin();
                auto it = graph.find(node);
                if (it != graph.end() && it->second.count(node)) {
                    double weight = node_weights.count(node) ? node_weights.at(node) : 0.0;
                    return {{node}, weight};
                }
                return {{}, 0.0};
            }
            
            // Similar to findMinCycle but with max instead of min
            map<int, int> best_edge;
            for (int i : scc) {
                auto it = graph.find(i);
                if (it == graph.end() || it->second.empty()) continue;
                
                double max_weight = -1e20;
                int best_j = -1;
                for (int j : it->second) {
                    if (scc.count(j) == 0) continue;
                    double w = node_weights.count(i) ? node_weights.at(i) : 0.0;
                    if (w > max_weight) {
                        max_weight = w;
                        best_j = j;
                    }
                }
                if (best_j != -1) {
                    best_edge[i] = best_j;
                }
            }
            
            set<int> nodes_with_incoming;
            for (const auto& p : best_edge) {
                nodes_with_incoming.insert(p.second);
            }
            
            set<int> active_nodes;
            for (int i : scc) {
                if (nodes_with_incoming.count(i) || best_edge.count(i)) {
                    active_nodes.insert(i);
                }
            }
            
            vector<int> cycle = findCycleInSubgraph(active_nodes, best_edge);
            if (cycle.empty()) {
                cycle = findAnyCycle(scc, graph);
            }
            
            if (cycle.empty()) return {{}, 0.0};
            
            const int max_iterations = 100;
            const double epsilon = 1e-9;
            
            for (int iter = 0; iter < max_iterations; iter++) {
                double sum = 0.0;
                for (int node : cycle) {
                    sum += node_weights.count(node) ? node_weights.at(node) : 0.0;
                }
                double z = cycle.size() > 0 ? sum / cycle.size() : 0.0;
                
                map<int, double> potentials;
                map<int, int> parent;
                set<int> visited;
                vector<int> queue;
                
                int root = cycle[0];
                queue.push_back(root);
                visited.insert(root);
                potentials[root] = 0.0;
                parent[root] = -1;
                
                bool improved = false;
                int improvement_source = -1, improvement_target = -1;
                
                while (!queue.empty()) {
                    int u = queue[0];
                    queue.erase(queue.begin());
                    
                    auto it = graph.find(u);
                    if (it != graph.end()) {
                        for (int v : it->second) {
                            if (scc.count(v) == 0) continue;
                            
                            double w = node_weights.count(u) ? node_weights.at(u) : 0.0;
                            double potential_v = potentials.count(v) ? potentials[v] : -1e20;
                            double new_potential = potentials[u] + w - z;
                            
                            if (new_potential - epsilon > potential_v) {
                                potentials[v] = new_potential;
                                parent[v] = u;
                                
                                bool v_in_cycle = false;
                                for (int c : cycle) {
                                    if (c == v) {
                                        v_in_cycle = true;
                                        break;
                                    }
                                }
                                
                                if (v_in_cycle && v != root) {
                                    improved = true;
                                    improvement_source = v;
                                    improvement_target = u;
                                    break;
                                }
                                
                                if (visited.count(v) == 0) {
                                    visited.insert(v);
                                    queue.push_back(v);
                                }
                            }
                        }
                    }
                    if (improved) break;
                }
                
                if (!improved) {
                    for (int u : scc) {
                        auto it = graph.find(u);
                        if (it == graph.end()) continue;
                        for (int v : it->second) {
                            if (scc.count(v) == 0) continue;
                            double w = node_weights.count(u) ? node_weights.at(u) : 0.0;
                            double pot_u = potentials.count(u) ? potentials[u] : -1e20;
                            double pot_v = potentials.count(v) ? potentials[v] : -1e20;
                            
                            if (z + pot_v - pot_u < w - epsilon) {
                                improved = true;
                                improvement_source = v;
                                improvement_target = u;
                                break;
                            }
                        }
                        if (improved) break;
                    }
                }
                
                if (!improved) {
                    return {cycle, z};
                }
                
                if (improvement_source != -1 && improvement_target != -1) {
                    vector<int> path;
                    int current = improvement_source;
                    while (current != -1 && current != improvement_target) {
                        path.push_back(current);
                        current = parent.count(current) ? parent[current] : -1;
                        if (current == improvement_source) break;
                    }
                    if (current == improvement_target) {
                        path.push_back(improvement_target);
                        cycle = reconstructCycle(cycle, path, improvement_source);
                    }
                }
            }
            
            double sum = 0.0;
            for (int node : cycle) {
                sum += node_weights.count(node) ? node_weights.at(node) : 0.0;
            }
            double z = cycle.size() > 0 ? sum / cycle.size() : 0.0;
            return {cycle, z};
        }
        
    private:
        static vector<int> findCycleInSubgraph(const set<int>& nodes, const map<int, int>& edges) {
            if (nodes.empty()) return {};
            
            // Use DFS to find cycle
            map<int, int> color;  // 0 = white, 1 = gray (in recursion stack), 2 = black
            map<int, int> parent;
            vector<int> cycle;
            
            function<bool(int)> dfs = [&](int u) -> bool {
                color[u] = 1;  // Gray
                auto it = edges.find(u);
                if (it != edges.end()) {
                    int v = it->second;
                    if (nodes.count(v)) {
                        if (color.count(v) == 0) {
                            parent[v] = u;
                            if (dfs(v)) return true;
                        } else if (color[v] == 1) {
                            // Found back edge - cycle detected
                            cycle.push_back(v);
                            int current = u;
                            while (current != v && current != -1) {
                                cycle.push_back(current);
                                current = parent.count(current) ? parent[current] : -1;
                                if (cycle.size() > nodes.size()) break;  // Safety
                            }
                            return true;
                        }
                    }
                }
                color[u] = 2;  // Black
                return false;
            };
            
            for (int node : nodes) {
                if (color.count(node) == 0) {
                    if (dfs(node)) {
                        reverse(cycle.begin(), cycle.end());
                        return cycle;
                    }
                }
            }
            return {};
        }
        
        static vector<int> findAnyCycle(const set<int>& scc, const map<int, set<int>>& graph) {
            // Simple DFS to find any cycle
            map<int, int> color;  // 0 = white, 1 = gray, 2 = black
            map<int, int> parent;
            vector<int> cycle;
            
            function<bool(int)> dfs = [&](int u) -> bool {
                color[u] = 1;
                auto it = graph.find(u);
                if (it != graph.end()) {
                    for (int v : it->second) {
                        if (scc.count(v) == 0) continue;
                        if (color.count(v) == 0) {
                            parent[v] = u;
                            if (dfs(v)) return true;
                        } else if (color[v] == 1) {
                            // Found back edge - cycle detected
                            cycle.push_back(v);
                            int current = u;
                            while (current != v && current != -1) {
                                cycle.push_back(current);
                                current = parent.count(current) ? parent[current] : -1;
                                if (cycle.size() > scc.size()) break;
                            }
                            return true;
                        }
                    }
                }
                color[u] = 2;
                return false;
            };
            
            for (int node : scc) {
                if (color.count(node) == 0) {
                    if (dfs(node)) {
                        reverse(cycle.begin(), cycle.end());
                        return cycle;
                    }
                }
            }
            return {};
        }
        
        static vector<int> reconstructCycle(const vector<int>& old_cycle, const vector<int>& path, int intersection) {
            // Simple reconstruction: use the path if it forms a cycle
            if (path.size() >= 2 && path[0] == path.back()) {
                return path;
            }
            // Otherwise try to merge with old cycle
            vector<int> new_cycle = old_cycle;
            // Find intersection point and replace segment
            for (size_t i = 0; i < old_cycle.size(); i++) {
                if (old_cycle[i] == intersection) {
                    // Replace from intersection
                    new_cycle.erase(new_cycle.begin() + i, new_cycle.end());
                    new_cycle.insert(new_cycle.end(), path.begin(), path.end());
                    break;
                }
            }
            return new_cycle;
        }
    };
    
    class InvariantMeasure {
    public:
        // Compute maximum entropy measure using Perron-Frobenius theorem
        static vector<double> computeMeasure(const map<int, set<int>>& graph, 
                                           const forward_list<Area>& areas,
                                           double epsilon,
                                           int max_iterations,
                                           double& out_entropy,
                                           double& out_lambda) {
            // Create mapping from area numbers to indices
            map<int, int> area_to_index;
            vector<int> index_to_area;
            int index = 0;
            for (const auto& area : areas) {
                area_to_index[area.number] = index;
                index_to_area.push_back(area.number);
                index++;
            }
            
            int n = index_to_area.size();
            if (n == 0) {
                out_entropy = 0.0;
                out_lambda = 0.0;
                return {};
            }
            
            // Step 1: Build transition matrix П (0/1 matrix)
            vector<vector<double>> Pi(n, vector<double>(n, 0.0));
            for (const auto& area : areas) {
                int i = area_to_index[area.number];
                auto it = graph.find(area.number);
                if (it != graph.end()) {
                    for (int target_num : it->second) {
                        auto target_it = area_to_index.find(target_num);
                        if (target_it != area_to_index.end()) {
                            int j = target_it->second;
                            Pi[i][j] = 1.0;
                        }
                    }
                }
            }
            
            // Step 2: Find maximum eigenvalue λ and left eigenvector e using power iteration
            // Left eigenvector: e * П = λ * e
            vector<double> e(n, 1.0); // Initialize with positive values
            // Normalize by L1 norm
            double sum_e = 0.0;
            for (int i = 0; i < n; i++) sum_e += e[i];
            if (sum_e > 0) {
                for (int i = 0; i < n; i++) e[i] /= sum_e;
            }
            
            double lambda = 0.0;
            double prev_lambda = 0.0;
            
            for (int iter = 0; iter < max_iterations; iter++) {
                // Compute e_new = e * П
                vector<double> e_new(n, 0.0);
                for (int i = 0; i < n; i++) {
                    for (int j = 0; j < n; j++) {
                        e_new[j] += e[i] * Pi[i][j];
                    }
                }
                
                // Estimate eigenvalue: λ = (e · (e * П)) / (e · e)
                double dot_ee = 0.0;
                double dot_eenew = 0.0;
                for (int i = 0; i < n; i++) {
                    dot_ee += e[i] * e[i];
                    dot_eenew += e[i] * e_new[i];
                }
                
                if (dot_ee > 1e-12) {
                    lambda = dot_eenew / dot_ee;
                } else {
                    lambda = 0.0;
                }
                
                // Normalize e_new by L2 norm
                double norm = 0.0;
                for (int i = 0; i < n; i++) norm += e_new[i] * e_new[i];
                norm = sqrt(norm);
                
                if (norm > 1e-12) {
                    for (int i = 0; i < n; i++) e_new[i] /= norm;
                }
                
                e = e_new;
                
                // Check convergence
                if (iter > 0 && abs(lambda - prev_lambda) < epsilon) {
                    cout << "Eigenvalue converged after " << (iter + 1) << " iterations: λ = " << lambda << endl;
                    break;
                }
                prev_lambda = lambda;
            }
            
            // Ensure e has positive components (should be by Perron-Frobenius, but normalize)
            double min_e = e[0];
            for (int i = 1; i < n; i++) {
                if (e[i] < min_e) min_e = e[i];
            }
            if (min_e <= 0) {
                // Add small positive value to ensure positivity
                for (int i = 0; i < n; i++) {
                    e[i] = max(e[i], 1e-10);
                }
                // Renormalize
                double sum = 0.0;
                for (int i = 0; i < n; i++) sum += e[i];
                if (sum > 0) {
                    for (int i = 0; i < n; i++) e[i] /= sum;
                }
            }
            
            out_lambda = lambda;
            
            if (lambda <= 1e-12) {
                cout << "Warning: Maximum eigenvalue is too small or zero. Matrix may be reducible." << endl;
                out_entropy = 0.0;
                return vector<double>(n, 0.0);
            }
            
            // Step 3: Build stochastic matrix P: P_ij = (π_ji * e_j) / (λ * e_i)
            vector<vector<double>> P(n, vector<double>(n, 0.0));
            for (int i = 0; i < n; i++) {
                if (e[i] > 1e-12) {
                    for (int j = 0; j < n; j++) {
                        // π_ji is Pi[j][i] (transposed)
                        P[i][j] = (Pi[j][i] * e[j]) / (lambda * e[i]);
                    }
                }
            }
            
            // Verify stochasticity: each row should sum to 1
            for (int i = 0; i < n; i++) {
                double row_sum = 0.0;
                for (int j = 0; j < n; j++) {
                    row_sum += P[i][j];
                }
                // Normalize if needed (should be close to 1 already)
                if (row_sum > 1e-12 && abs(row_sum - 1.0) > 1e-6) {
                    for (int j = 0; j < n; j++) {
                        P[i][j] /= row_sum;
                    }
                }
            }
            
            // Step 4: Find stationary distribution m for P: m * P = m
            vector<double> m(n, 1.0 / n); // Initialize with uniform distribution
            for (int iter = 0; iter < max_iterations; iter++) {
                vector<double> m_new(n, 0.0);
                // m_new = m * P
                for (int i = 0; i < n; i++) {
                    for (int j = 0; j < n; j++) {
                        m_new[j] += m[i] * P[i][j];
                    }
                }
                
                // Normalize
                double sum_m = 0.0;
                for (int i = 0; i < n; i++) sum_m += m_new[i];
                if (sum_m > 1e-12) {
                    for (int i = 0; i < n; i++) m_new[i] /= sum_m;
                }
                
                // Check convergence
                double max_change = 0.0;
                for (int i = 0; i < n; i++) {
                    double change = abs(m_new[i] - m[i]);
                    max_change = max(max_change, change);
                }
                
                m = m_new;
                
                if (max_change < epsilon) {
                    cout << "Stationary distribution converged after " << (iter + 1) << " iterations" << endl;
                    break;
                }
            }
            
            // Step 5: Build flow m_ij = P_ij * m_i
            vector<vector<double>> m_ij(n, vector<double>(n, 0.0));
            for (int i = 0; i < n; i++) {
                for (int j = 0; j < n; j++) {
                    m_ij[i][j] = P[i][j] * m[i];
                }
            }
            
            // Step 6: Compute entropy h_m = -Σ m_ij ln(m_ij) + Σ m_i ln(m_i)
            double entropy = 0.0;
            const double eps = 1e-15; // Small value to avoid log(0)
            
            // First term: -Σ m_ij ln(m_ij)
            for (int i = 0; i < n; i++) {
                for (int j = 0; j < n; j++) {
                    if (m_ij[i][j] > eps) {
                        entropy -= m_ij[i][j] * log(m_ij[i][j]);
                    }
                }
            }
            
            // Second term: +Σ m_i ln(m_i)
            for (int i = 0; i < n; i++) {
                if (m[i] > eps) {
                    entropy += m[i] * log(m[i]);
                }
            }
            
            out_entropy = entropy;
            
            cout << "Maximum eigenvalue λ = " << lambda << endl;
            cout << "Entropy h_m = " << entropy << endl;
            if (lambda > 1e-12) {
                double ln_lambda = log(lambda);
                cout << "ln(λ) = " << ln_lambda << endl;
                cout << "Difference |h_m - ln(λ)| = " << abs(entropy - ln_lambda) << endl;
            }
            
            // Return measure on vertices: m_i
            return m;
        }
    };

    inline void update_root_area() {
        S = Area(Point(xmin, ymax), Point(xmax, ymin), 1);
    }

    inline void reset_deleted_for_run(int maxIter) {
        deleted.assign((size_t)calc_max_size(maxIter), false);
    }

    class TarjanSCC {
    public:
        int index = 0;
        vector<int> st;
        map<int, int> ids;
        map<int, int> lowlink;
        set<int> sccs;  // Union of all nodes in cycles (for backward compatibility)
        vector<set<int>> scc_list;  // List of strongly connected components
        
        TarjanSCC(map<int, set<int>>& graph) {
            for (const auto& pair : graph) {
                int node = pair.first;
                if (!lowlink.count(node)) {
                    this->tarjan(node, graph);
                }
            }
        }
        
        void tarjan(int v, map<int, set<int>>& graph) {
            this->ids[v] = this->index;
            this->lowlink[v] = this->index;
            ++index;
            this->st.push_back(v);
            // Check if node v exists in graph before accessing
            auto it = graph.find(v);
            if (it != graph.end()) {
                for (int neighbour : it->second) {
                    if (!ids.count(neighbour)) {
                        this->tarjan(neighbour, graph);
                        this->lowlink[v] = min(this->lowlink[v], this->lowlink[neighbour]);
                    }
                    else if (find(st.begin(), st.end(), neighbour) != st.end()) {
                        this->lowlink[v] = min(this->lowlink[v], this->ids[neighbour]);
                    }
                }
            }
            if (this->ids[v] == this->lowlink[v]) {
                set<int> scc;
                while (true) {
                    int node = *(st.end() - 1);
                    st.pop_back();
                    scc.insert(node);
                    if (node == v) {
                        break;
                    }
                }
                // Include all SCCs (even single nodes if they have self-loops)
                // Check if SCC has at least one cycle (size > 1 or self-loop)
                bool has_cycle = (scc.size() > 1);
                if (!has_cycle && scc.size() == 1) {
                    int node = *scc.begin();
                    auto it = graph.find(node);
                    if (it != graph.end() && it->second.count(node)) {
                        has_cycle = true;  // Self-loop
                    }
                }
                // Only add SCC if it has a cycle (size > 1 or self-loop)
                // This matches the reference implementation behavior
                if (has_cycle) {
                    scc_list.push_back(scc);
                    for (auto el : scc) {
                        sccs.insert(el);
                    }
                }
            }
        }
    };


    inline void get_points(Area& s, vector<Point>& points)
    {
        vector<double> xs(n);
        vector<double> ys(m);
        for (int i = 0; i < n; i++) {
            xs[i] = s.A.x + i * s.hx / (n - 1);
        }
        for (int i = 0; i < m; i++) {
            ys[i] = s.A.y - i * s.hy / (m - 1);
        }
        for (int i = 0; i < m; i++) {
            for (int j = 0; j < n; j++) {
                points.push_back(display_point(Point(xs[j], ys[i])));
            }
        }
    }
    inline void split_first(Area& s, forward_list<Area>& areas) {
        forward_list<Area> new_areas(ROW * COLUMN);
        areas = new_areas;
        vector<double> xs(ROW + 1);
        vector<double> ys(COLUMN + 1);
        for (int i = 0; i < ROW + 1; i++) {
            xs[i] = s.A.x + i * s.hx / ROW;
        }
        for (int i = 0; i < COLUMN + 1; i++) {
            ys[i] = s.A.y - i * s.hy / COLUMN;
        }
        auto it = areas.begin();
        for (int i = 0; i < COLUMN; i++) {
            for (int j = 0; j < ROW; j++) {
                *it = Area(Point(xs[j], ys[i]), Point(xs[j + 1], ys[i + 1]), i * ROW + j + 1);
                ++it;
            }
        }
    }
    inline void get_new_numbers(int number, int iter, int* new_numbers) {
        int in_row_before = ROW * (int)pow(2, iter - 1);
        int row = (int)((number - 1) / in_row_before);
        int col = (number - 1) % in_row_before;
        int n1 = row * 4 * in_row_before + col * 2 + 1;
        int in_row_after = in_row_before * 2;
        int n2 = n1 + 1;
        int n3 = n1 + in_row_after;
        int n4 = n3 + 1;
        new_numbers[0] = n1;
        new_numbers[1] = n2;
        new_numbers[2] = n3;
        new_numbers[3] = n4;
    }

    inline void split_four(Area& s, vector<Area>& new_areas, int iter) {
        double x0 = (s.A.x + s.B.x) / 2;
        double y0 = (s.A.y + s.B.y) / 2;
        int new_numbers[4];
        get_new_numbers(s.number, iter, new_numbers);
        Area A1(Point(s.A.x, s.A.y), Point(x0, y0), new_numbers[0]);
        Area A2(Point(x0, s.A.y), Point(s.B.x, y0), new_numbers[1]);
        Area A3(Point(s.A.x, y0), Point(x0, s.B.y), new_numbers[2]);
        Area A4(Point(x0, y0), Point(s.B.x, s.B.y), new_numbers[3]);
        if (new_numbers[0] < (int)deleted.size()) deleted[new_numbers[0]] = 0;
        if (new_numbers[1] < (int)deleted.size()) deleted[new_numbers[1]] = 0;
        if (new_numbers[2] < (int)deleted.size()) deleted[new_numbers[2]] = 0;
        if (new_numbers[3] < (int)deleted.size()) deleted[new_numbers[3]] = 0;
        new_areas[0] = A4;
        new_areas[1] = A3;
        new_areas[2] = A2;
        new_areas[3] = A1;
    }

    inline void update_deleted(int iter) {
        long long new_size = calc_max_size(iter);
        if ((long long)deleted.size() < new_size) {
            deleted.resize((size_t)new_size, false);
        }
        auto new_deleted = deleted;
        for (int i = 1; i < ROW * COLUMN * (int)pow(4, iter - 1); i++) {
            if (i < (int)deleted.size() && deleted[i] == 1) {
                int new_numbers[4];
                get_new_numbers(i, iter, new_numbers);
                if (new_numbers[0] < (int)new_deleted.size()) new_deleted[new_numbers[0]] = 1;
                if (new_numbers[1] < (int)new_deleted.size()) new_deleted[new_numbers[1]] = 1;
                if (new_numbers[2] < (int)new_deleted.size()) new_deleted[new_numbers[2]] = 1;
                if (new_numbers[3] < (int)new_deleted.size()) new_deleted[new_numbers[3]] = 1;
            }
        }
        deleted = new_deleted;
    }
    
    // Projective space helper functions
    // Calculate maximum number of cells per chart for given iteration
    inline long long calc_cells_per_chart(int iter) {
        int cells_per_side = ROW * (int)pow(2, iter);
        return (long long)cells_per_side * cells_per_side;
    }
    
    // Convert cell number to chart and local cell number
    // Returns: (chart, local_cell_number)
    // Note: cell_num is 1-indexed (as returned by encode_cell_number)
    inline pair<int, int> decode_cell_number(long long cell_num, int iter) {
        long long cells_per_chart = calc_cells_per_chart(iter);
        cell_num = cell_num - 1;  // Convert to 0-indexed for calculation
        int chart = (int)(cell_num / cells_per_chart) + 1;
        long long local_num = cell_num % cells_per_chart;
        return {chart, (int)local_num};
    }
    
    // Convert chart and local cell number to global cell number
    // Returns: global cell number (1-indexed, as in reference implementation)
    inline long long encode_cell_number(int chart, int local_num, int iter) {
        long long cells_per_chart = calc_cells_per_chart(iter);
        long long result = (long long)(chart - 1) * cells_per_chart + local_num + 1;  // +1 for 1-indexing
        return result;
    }
    
    // Get cell coordinates from local cell number in a chart
    // Returns: (min_x, max_x, min_y, max_y) in chart coordinates [-1,1]
    inline tuple<double, double, double, double> get_cell_coords(int local_num, int iter) {
        int cells_per_side = ROW * (int)pow(2, iter);
        double cell_size = 2.0 / cells_per_side;  // Each chart is [-1,1]x[-1,1]
        
        int row = local_num / cells_per_side;
        int col = local_num % cells_per_side;
        
        double min_x = -1.0 + col * cell_size;
        double max_x = min_x + cell_size;
        double min_y = -1.0 + row * cell_size;
        double max_y = min_y + cell_size;
        
        return {min_x, max_x, min_y, max_y};
    }
    
    // Find cell number in chart from coordinates (based on reference implementation)
    // Reference: new_cell = L/u*floor((1-z_new)/u)+ceil((y_new+1)/u) for chart 1
    // For chart 1: coord1 is y (horizontal), coord2 is z (vertical, 1 at top, -1 at bottom)
    // For chart 2: coord1 is x (horizontal), coord2 is z (vertical, 1 at top, -1 at bottom)
    // For chart 3: coord1 is x (horizontal), coord2 is y (vertical, 1 at top, -1 at bottom)
    inline int find_cell_in_chart(int chart, double coord1, double coord2, int iter) {
        int cells_per_side = ROW * (int)pow(2, iter);
        double cell_size = 2.0 / cells_per_side;
        double L_over_u = (double)cells_per_side;
        
        // Clamp coordinates to valid range
        coord1 = max(-1.0, min(1.0, coord1));
        coord2 = max(-1.0, min(1.0, coord2));
        
        int col, row;
        
        // Reference implementation formulas:
        // Chart 1: new_cell = L/u*floor((1-z_new)/u)+ceil((y_new+1)/u)
        // Chart 2: new_cell = L/u*floor((1-z_new)/u)+ceil((x_new+1)/u)+num_cells
        // Chart 3: new_cell = L/u*floor((1-y_new)/u)+ceil((x_new+1)/u)+2*num_cells
        
        if (chart == 1) {
            // Chart 1: coord1=y (horizontal), coord2=z (vertical, inverted)
            row = (int)floor((1.0 - coord2) / cell_size);
            col = (int)ceil((coord1 + 1.0) / cell_size) - 1;
        } else if (chart == 2) {
            // Chart 2: coord1=x (horizontal), coord2=z (vertical, inverted)
            row = (int)floor((1.0 - coord2) / cell_size);
            col = (int)ceil((coord1 + 1.0) / cell_size) - 1;
        } else { // chart == 3
            // Chart 3: coord1=x (horizontal), coord2=y (vertical, inverted)
            row = (int)floor((1.0 - coord2) / cell_size);
            col = (int)ceil((coord1 + 1.0) / cell_size) - 1;
        }
        
        // Clamp to valid range (important for boundary cases)
        row = max(0, min(cells_per_side - 1, row));
        col = max(0, min(cells_per_side - 1, col));
        
        return (int)(row * L_over_u + col);
    }
    
    // Initialize three charts for projective space
    // Coordinate system: 
    // Chart 1: (y, z) where y in [-1,1] horizontal, z in [1,-1] vertical (top=1, bottom=-1)
    // Chart 2: (x, z) where x in [-1,1] horizontal, z in [1,-1] vertical
    // Chart 3: (x, y) where x in [-1,1] horizontal, y in [1,-1] vertical
    inline void init_projective_charts(int iter, forward_list<Area>& areas) {
        areas.clear();
        int cells_per_side = ROW * (int)pow(2, iter);
        double cell_size = 2.0 / cells_per_side;
        
        // Create areas for all three charts
        auto it = areas.before_begin();
        for (int chart = 1; chart <= 3; chart++) {
            for (int row = 0; row < cells_per_side; row++) {
                for (int col = 0; col < cells_per_side; col++) {
                    // Horizontal coordinate: from -1 to 1
                    double coord1_min = -1.0 + col * cell_size;
                    double coord1_max = coord1_min + cell_size;
                    
                    // Vertical coordinate: from 1 to -1 (inverted, top to bottom)
                    double coord2_max = 1.0 - row * cell_size;
                    double coord2_min = coord2_max - cell_size;
                    
                    int local_num = row * cells_per_side + col;
                    long long cell_num = encode_cell_number(chart, local_num, iter);
                    
                    // Store coordinates: A is top-left (coord1_min, coord2_max), B is bottom-right (coord1_max, coord2_min)
                    Point A(coord1_min, coord2_max);
                    Point B(coord1_max, coord2_min);
                    
                    // Check if cell_num fits in int (should be safe for reasonable iterations)
                    if (cell_num > INT_MAX) {
                        cerr << "Warning: cell number " << cell_num << " exceeds INT_MAX" << endl;
                    }
                    it = areas.insert_after(it, Area(A, B, (int)cell_num, chart));
                }
            }
        }
    }
    
    // Split projective area into 4 smaller areas
    inline void split_projective_area(Area& area, vector<Area>& new_areas, int iter) {
        double coord1_mid = (area.A.x + area.B.x) / 2.0;
        double coord2_mid = (area.A.y + area.B.y) / 2.0;
        
        // Decode current cell number to get chart and local number
        auto decoded = decode_cell_number(area.number, iter - 1);
        int chart = decoded.first;
        int local_num = decoded.second;
        
        // Calculate new local numbers for 4 subcells (based on reference implementation)
        int cells_per_side = ROW * (int)pow(2, iter - 1);
        int row = local_num / cells_per_side;
        int col = local_num % cells_per_side;
        
        int new_cells_per_side = cells_per_side * 2;
        int new_row_base = row * 2;
        int new_col_base = col * 2;
        
        int new_local_nums[4] = {
            new_row_base * new_cells_per_side + new_col_base,
            new_row_base * new_cells_per_side + new_col_base + 1,
            (new_row_base + 1) * new_cells_per_side + new_col_base,
            (new_row_base + 1) * new_cells_per_side + new_col_base + 1
        };
        
        // Create 4 new areas (top-left, top-right, bottom-left, bottom-right)
        // Note: coord2_max (A.y) is at top, coord2_min (B.y) is at bottom
        new_areas[0] = Area(Point(area.A.x, area.A.y), Point(coord1_mid, coord2_mid), 
                           (int)encode_cell_number(chart, new_local_nums[0], iter), chart);
        new_areas[1] = Area(Point(coord1_mid, area.A.y), Point(area.B.x, coord2_mid),
                           (int)encode_cell_number(chart, new_local_nums[1], iter), chart);
        new_areas[2] = Area(Point(area.A.x, coord2_mid), Point(coord1_mid, area.B.y),
                           (int)encode_cell_number(chart, new_local_nums[2], iter), chart);
        new_areas[3] = Area(Point(coord1_mid, coord2_mid), Point(area.B.x, area.B.y),
                           (int)encode_cell_number(chart, new_local_nums[3], iter), chart);
    }
    
    // Build symbolic image for projective space (based on reference implementation)
    inline void build_projective_graph(int iter) {
        graph.clear();
        
        int cells_per_side = ROW * (int)pow(2, iter);
        double cell_size = 2.0 / cells_per_side;
        double du = cell_size / 11.0;  // Sample step as in reference code
        
        // For each area, sample points and find their images
        for (const auto& area : areas) {
            set<int> target_cells;
            
            // Get coordinates based on chart type
            double coord1_min, coord1_max, coord2_min, coord2_max;
            if (area.chart == 1) {
                // Chart 1: (y, z) coordinates
                coord1_min = area.A.x;  // y coordinate
                coord1_max = area.B.x;
                coord2_max = area.A.y;  // z coordinate (top)
                coord2_min = area.B.y;  // z coordinate (bottom)
            } else if (area.chart == 2) {
                // Chart 2: (x, z) coordinates
                coord1_min = area.A.x;  // x coordinate
                coord1_max = area.B.x;
                coord2_max = area.A.y;  // z coordinate (top)
                coord2_min = area.B.y;  // z coordinate (bottom)
            } else { // area.chart == 3
                // Chart 3: (x, y) coordinates
                coord1_min = area.A.x;  // x coordinate
                coord1_max = area.B.x;
                coord2_max = area.A.y;  // y coordinate (top)
                coord2_min = area.B.y;  // y coordinate (bottom)
            }
            
            // Sample points inside the cell (avoiding boundaries as in reference)
            for (double i = du; i < cell_size; i += du) {
                for (double j = du; j < cell_size; j += du) {
                    double coord1 = coord1_min + i;
                    double coord2 = coord2_max - j;  // Note: coord2 goes from max to min
                    
                    // Apply projective transformation
                    auto transformed = projective_transform(area.chart, coord1, coord2);
                    int new_chart = transformed.first;
                    Point new_coords = transformed.second;
                    
                    // Check if coordinates are within [-1, 1]
                    if (new_coords.x < -1.0 || new_coords.x > 1.0 || 
                        new_coords.y < -1.0 || new_coords.y > 1.0) {
                        continue;  // Point is outside chart bounds
                    }
                    
                    // Find cell number in new chart
                    int local_cell = find_cell_in_chart(new_chart, new_coords.x, new_coords.y, iter);
                    long long target_cell_num = encode_cell_number(new_chart, local_cell, iter);
                    
                    target_cells.insert((int)target_cell_num);
                }
            }
            
            graph[area.number] = target_cells;
        }
    }

    inline void symbolic_display(int iter)
    {
        if (currentMap == MapType::Projective) {
            // Projective space: work with three charts
            graph.clear();
            
            // Ensure deleted vector is large enough for current iteration
            // For projective space: 3 charts, each with (ROW * 2^iter) * (COLUMN * 2^iter) cells
            long long cells_per_chart = calc_cells_per_chart(iter);
            long long max_cells = 3 * cells_per_chart;  // Maximum cell number (1-indexed, so need +1, but we use >= check)
            if ((long long)deleted.size() < max_cells + 1) {
                deleted.resize((size_t)(max_cells + 1), false);
            }
            
            // Initialize or split areas
            if (iter == 0) {
                init_projective_charts(iter, areas);
            } else {
                forward_list<Area> new_areas = { Area() };
                vector<Area> splitted(4);
                auto new_it = new_areas.before_begin();
                for (auto it = areas.begin(); it != areas.end(); ++it) {
                    split_projective_area(*it, splitted, iter);
                    for (auto& area : splitted) {
                        new_it = new_areas.insert_after(new_it, area);
                    }
                }
                new_areas.pop_front();
                areas = new_areas;
            }
            
            // Build graph for projective space
            build_projective_graph(iter);
        } else {
            // Original 2D space logic
            graph.clear();
            update_deleted(iter);
            // Keep root area in sync with current bounds
            if (iter == 0) {
                update_root_area();
            }
            if (iter == 0) {
                split_first(S, areas);
            }
            else {
                forward_list<Area> new_areas = { Area() };
                vector<Area> splitted(4);
                auto new_it = new_areas.begin();
                for (auto it = areas.begin(); it != areas.end(); ++it) {
                    split_four(*it, splitted, iter);
                    for (auto& area : splitted) {
                        new_it = new_areas.insert_after(new_it, area);
                    }
                }
                new_areas.pop_front();
                areas = new_areas;
            }
            graph.clear();
            double in_row = ROW * pow(2, iter);
            double in_col = COLUMN * pow(2, iter);
            double sizex = S.hx / in_row;
            double sizey = S.hy / in_col;
            for (auto area : areas) {
                set<int> s;
                vector<Point> points;
                get_points(area, points);
                for (auto point : points) {
                    if ((point.x < xmin) || (point.x > xmax) || (point.y > ymax)
                        || (point.y < ymin)) {
                        continue;
                    }
                    int num = (int)((S.A.y - point.y) / sizey) * in_row + (int)((point.x - S.A.x) / sizex) + 1;
                    if (num > ROW * COLUMN * pow(4, iter)) {
                        continue;
                    }
                    if (num < (int)deleted.size() && !deleted[num]) {
                        s.insert(num);
                    }
                }
                graph[area.number] = s;
            }
        }
    }

    inline void update() {
        TarjanSCC t(graph);
        set<int> remained = t.sccs;
        amount = remained.size();
        forward_list<Area> new_areas(amount);
        auto new_it = new_areas.begin();
        for (auto it = areas.begin(); it != areas.end(); ++it) {
            if (remained.count((*it).number)) {
                *new_it = *it;
                ++new_it;
            }
            else {
                // Ensure deleted vector is large enough before accessing
                if ((*it).number >= 0 && (*it).number < (int)deleted.size()) {
                    deleted[(*it).number] = 1;
                }
            }
        }
        areas = new_areas;
        // Save base SCCs and area->component mapping (only for remained areas)
        base_scc_list_last = t.scc_list;
        base_area_to_component.clear();
        for (size_t idx = 0; idx < base_scc_list_last.size(); ++idx) {
            for (int v : base_scc_list_last[idx]) {
                if (remained.count(v)) base_area_to_component[v] = (int)idx;
            }
        }
    }

    inline void iterate(int K) {
        // fresh run: clear state based on requested depth
        if (currentMap != MapType::Projective) {
            update_root_area();
            reset_deleted_for_run(K);
            areas = forward_list<Area>(ROW * COLUMN);
        } else {
            // For projective space, initialize empty areas list
            areas.clear();
            graph.clear();
            // Initialize deleted vector with enough size for maximum iteration
            reset_deleted_for_run(K);
            // Also ensure it's large enough for iter=0
            long long cells_per_chart_0 = calc_cells_per_chart(0);
            long long max_cells_0 = 3 * cells_per_chart_0;
            if ((long long)deleted.size() < max_cells_0 + 1) {
                deleted.resize((size_t)(max_cells_0 + 1), false);
            }
        }
        for (int i = 0; i < K; i++) {
            symbolic_display(i);
            update();
            cout << amount << endl;
        }
    }

    inline void iterate_more(int iter) {
        // ensure capacity if depth increased
        if ((long long)deleted.size() < calc_max_size(iter)) {
            deleted.resize((size_t)calc_max_size(iter), false);
        }
        update_root_area();
        symbolic_display(iter - 1);
        update();
    }
    
    // Build Pf graph over current phase partition and extract invariant directions per Ω_i components (Ω_{ik})
    inline void computeProjectiveBundleDirections(int dir_bins_per_chart = 12, int samples_per_side = 2) {
        directions_computed = false;
        invariant_directions_by_area.clear();
        omega_bundle_components.clear();
        omega_dir_at_area.clear();
        last_dir_bins_used = dir_bins_per_chart;
        if (currentMap == MapType::Projective) return; // not applicable to 3x3 projective mode
        if (areas.empty()) return;

        // Estimate current grid resolution
        int iter_est = max(0, MAX_ITER - 1);
        double in_row = ROW * pow(2, iter_est);
        double in_col = COLUMN * pow(2, iter_est);
        double sizex = S.hx / in_row;
        double sizey = S.hy / in_col;

        auto locate_base_cell = [&](double x, double y) -> int {
            if ((x < xmin) || (x > xmax) || (y > ymax) || (y < ymin)) return -1;
            int num = (int)((S.A.y - y) / sizey) * (int)in_row + (int)((x - S.A.x) / sizex) + 1;
            return num;
        };

        struct NodeKey { int base; int chart; int bin; };
        auto key_to_id = [&](const NodeKey& k) -> long long {
            return ((long long)k.base << 20) | ((long long)k.chart << 16) | (long long)k.bin;
        };

        map<long long, set<long long>> bundle_graph;

        // Sampling offsets
        vector<pair<double,double>> sample_offsets;
        for (int i = 0; i < samples_per_side; ++i) {
            for (int j = 0; j < samples_per_side; ++j) {
                double ox = (i + 0.5) / samples_per_side;
                double oy = (j + 0.5) / samples_per_side;
                sample_offsets.push_back({ox, oy});
            }
        }

        auto bin_from_coord = [&](double coord) -> int {
            double t = (coord + 1.0) * 0.5;
            int b = (int)floor(t * dir_bins_per_chart);
            if (b < 0) b = 0; if (b >= dir_bins_per_chart) b = dir_bins_per_chart - 1;
            return b;
        };

        // Build transitions
        for (const auto& area : areas) {
            double ax = area.A.x, ay = area.A.y;
            double bx = area.B.x, by = area.B.y;
            double w = (bx - ax);
            double h = (ay - by);

            for (int chart = 1; chart <= 2; ++chart) {
                for (int bin = 0; bin < dir_bins_per_chart; ++bin) {
                    double coord = -1.0 + (bin + 0.5) * (2.0 / dir_bins_per_chart);
                    auto v = chart_coord_to_dir(chart, coord);

                    NodeKey nk_from{area.number, chart, bin};
                    long long from_id = key_to_id(nk_from);

                    set<long long> targets;
                    for (auto off : sample_offsets) {
                        double x = ax + off.first * w;
                        double y = ay - off.second * h;

                        Point x1 = display_point(Point(x, y));
                        double J[2][2]; jacobian_at(x, y, J);
                        pair<double,double> Je = { J[0][0]*v.first + J[0][1]*v.second,
                                                   J[1][0]*v.first + J[1][1]*v.second };
                        auto e1 = normalize_direction(Je);

                        int base_to = locate_base_cell(x1.x, x1.y);
                        if (base_to < 1) continue;
                        auto cc = dir_to_chart_coord(e1);
                        int chart_to = cc.first;
                        int bin_to = bin_from_coord(cc.second);
                        NodeKey nk_to{base_to, chart_to, bin_to};
                        long long to_id = key_to_id(nk_to);
                        targets.insert(to_id);
                    }
                    if (!targets.empty()) bundle_graph[from_id] = targets;
                }
            }
        }

        // Partition by base Ω_i components and run SCC per Ω_i
        map<int, vector<long long>> nodes_by_baseComp;
        for (const auto& p : bundle_graph) {
            long long code = p.first;
            int base = (int)(code >> 20);
            auto itc = base_area_to_component.find(base);
            if (itc == base_area_to_component.end()) continue;
            nodes_by_baseComp[itc->second].push_back(code);
        }

        for (auto &bc : nodes_by_baseComp) {
            int baseCompId = bc.first;
            const auto &nodeList = bc.second;
            // Build induced subgraph for this base component
            set<long long> nodeSet(nodeList.begin(), nodeList.end());
            map<int,set<int>> g2;
            map<long long,int> idmap; int nextId=1;
            auto get_small = [&](long long x){ auto it=idmap.find(x); if(it!=idmap.end()) return it->second; int v=(nextId++); idmap[x]=v; return v; };
            for (long long ucode : nodeSet) {
                int u = get_small(ucode);
                auto itN = bundle_graph.find(ucode);
                if (itN == bundle_graph.end()) continue;
                for (auto vcode : itN->second) {
                    if (nodeSet.count(vcode)) g2[u].insert(get_small(vcode));
                }
            }
            vector<long long> rev_id(nextId+1, 0);
            for (auto &kv : idmap) rev_id[kv.second] = kv.first;
            TarjanSCC tarjan_bundle(g2);

            // Save Ω_{ik} as sets of node codes
            vector<set<long long>> comps;
            for (const auto& scc : tarjan_bundle.scc_list) {
                set<long long> comp;
                for (int nid : scc) comp.insert(rev_id[nid]);
                if (!comp.empty()) comps.push_back(move(comp));
            }
            omega_bundle_components[baseCompId] = comps;

            // Compute averaged directions per area for each k
            for (size_t k = 0; k < comps.size(); ++k) {
                // group by base area
                map<int, vector<pair<double,double>>> dirs_by_area;
                for (auto code : comps[k]) {
                    int base = (int)(code >> 20);
                    int chart = (int)((code >> 16) & 0xF);
                    int bin = (int)(code & 0xFFFF);
                    double coord = -1.0 + (bin + 0.5) * (2.0 / dir_bins_per_chart);
                    auto v = chart_coord_to_dir(chart, coord);
                    dirs_by_area[base].push_back(v);
                }
                for (auto &kv2 : dirs_by_area) {
                    int areaNum = kv2.first;
                    double sx=0.0, sy=0.0;
                    for (auto v : kv2.second) { auto vn = normalize_direction(v); sx += vn.first; sy += vn.second; }
                    double norm = sqrt(sx*sx + sy*sy);
                    if (norm > 1e-12) { sx/=norm; sy/=norm; }
                    omega_dir_at_area[{areaNum, (int)k}] = {sx, sy};
                }
            }
        }

        // For quick overlay, keep up to two directions per area from its base component Ω_i
        for (const auto &ap : base_area_to_component) {
            int areaNum = ap.first; int bcId = ap.second;
            vector<pair<double,double>> dirs;
            for (int k = 0; k < 2; ++k) {
                auto it = omega_dir_at_area.find({areaNum, k});
                if (it != omega_dir_at_area.end()) dirs.push_back(it->second);
            }
            if (!dirs.empty()) invariant_directions_by_area[areaNum] = dirs;
        }

        directions_computed = true;
    }

    // Build invariance check report: defects for E_k and eigen info near fixed points
    inline void computeInvarianceReport(int max_samples_per_comp = 200) {
        invariance_report.clear();
        if (areas.empty()) { invariance_report = "Нет ячеек"; return; }
        // Representative centers
        map<int, Point> area_center;
        for (const auto& area : areas) {
            area_center[area.number] = Point((area.A.x + area.B.x) * 0.5, (area.A.y + area.B.y) * 0.5);
        }
        struct Stat { int cnt=0; double sum=0.0; double maxv=0.0; } stats[2];
        auto vec_diff = [](pair<double,double> a, pair<double,double> b){
            double dx=a.first-b.first, dy=a.second-b.second; double d1=sqrt(dx*dx+dy*dy);
            double dx2=a.first+b.first, dy2=a.second+b.second; double d2=sqrt(dx2*dx2+dy2*dy2);
            return min(d1,d2);
        };
        int used[2] = {0,0};
        // grid metrics
        int iter_est = max(0, MAX_ITER - 1);
        double in_row = ROW * pow(2, iter_est);
        double in_col = COLUMN * pow(2, iter_est);
        double sizex = S.hx / in_row;
        double sizey = S.hy / in_col;
        for (const auto& area : areas) {
            for (int k=0;k<2;k++) {
                auto it = omega_dir_at_area.find({area.number,k});
                if (it==omega_dir_at_area.end()) continue;
                if (used[k] >= max_samples_per_comp) continue;
                auto p = area_center[area.number];
                Point q = display_point(p);
                double J[2][2]; jacobian_at(p.x,p.y,J);
                auto e = normalize_direction(it->second);
                pair<double,double> Je = { J[0][0]*e.first + J[0][1]*e.second,
                                           J[1][0]*e.first + J[1][1]*e.second };
                auto e1 = normalize_direction(Je);
                int num_to = (int)((S.A.y - q.y) / sizey) * (int)in_row + (int)((q.x - S.A.x) / sizex) + 1;
                auto it2 = omega_dir_at_area.find({num_to,k});
                if (it2==omega_dir_at_area.end()) continue;
                double defect = vec_diff(e1, normalize_direction(it2->second));
                stats[k].cnt++; stats[k].sum += defect; stats[k].maxv = max(stats[k].maxv, defect);
                used[k]++;
            }
        }
        struct FP { double d; int area; Point p; double tr, det; pair<double,double> evals; double J00, J01, J10, J11; };
        vector<FP> fps;
        for (const auto& area : areas) {
            Point p = area_center[area.number];
            Point q = display_point(p);
            double d = hypot(q.x-p.x, q.y-p.y);
            double J[2][2]; jacobian_at(p.x,p.y,J);
            double tr = J[0][0]+J[1][1];
            double det = J[0][0]*J[1][1]-J[0][1]*J[1][0];
            double disc = tr*tr - 4*det; disc = disc<0?0:disc;
            double l1 = 0.5*(tr + sqrt(disc));
            double l2 = 0.5*(tr - sqrt(disc));
            fps.push_back({d, area.number, p, tr, det, {l1,l2}, J[0][0], J[0][1], J[1][0], J[1][1]});
        }
        sort(fps.begin(), fps.end(), [](const FP&a,const FP&b){return a.d<b.d;});
        if (fps.size()>5) fps.resize(5);
        ostringstream os; os.setf(std::ios::fixed); os.precision(6);
        os << "Проверка инвариантности (сэмплов на компоненту ≤ "<<max_samples_per_comp<<")\n";
        for (int k=0;k<2;k++) if (stats[k].cnt>0)
            os << "E_"<<(k+1)<<": avg defect="<<(stats[k].sum/stats[k].cnt)<<", max="<<stats[k].maxv<<", n="<<stats[k].cnt<<"\n";
        os << "\nНеподвижные (приближённо) точки (топ-5 по |f(x)-x|):\n";
        for (auto &f : fps) {
            os << "area="<<f.area<<", |f(x)-x|="<<f.d<<", tr="<<f.tr
               << ", det="<<f.det<<", eigs=["<<f.evals.first<<", "<<f.evals.second<<"]\n";
            os << "  A = [["<<f.J00<<", "<<f.J01<<"], ["<<f.J10<<", "<<f.J11<<"]]\n";
        }

        // Approximate period-6 points in Ω1 (component index 1): pick up to 6 area centers minimizing |f^6(p)-p|
        if (base_scc_list_last.size() > 1) {
            const set<int>& omega1 = base_scc_list_last[1];
            if (!omega1.empty()) {
                struct Cand { double d; int area; Point p; };
                vector<Cand> cands;
                auto iterate6 = [&](Point p){ Point q=p; for(int i=0;i<6;i++) q = display_point(q); return q; };
                // grid metrics for separation threshold
                int iter_est2 = max(0, MAX_ITER - 1);
                double in_row2 = ROW * pow(2, iter_est2);
                double in_col2 = COLUMN * pow(2, iter_est2);
                double sizex2 = S.hx / in_row2;
                double sizey2 = S.hy / in_col2;
                double sep = 2.0 * sqrt(sizex2*sizex2 + sizey2*sizey2);
                for (const auto& area : areas) {
                    if (!omega1.count(area.number)) continue;
                    Point p = {0.5*(area.A.x+area.B.x), 0.5*(area.A.y+area.B.y)};
                    Point q6 = iterate6(p);
                    double d = hypot(q6.x - p.x, q6.y - p.y);
                    cands.push_back({d, area.number, p});
                }
                sort(cands.begin(), cands.end(), [](const Cand&a,const Cand&b){return a.d<b.d;});
                vector<Cand> picked;
                for (const auto& c : cands) {
                    bool far_enough = true;
                    for (const auto& p2 : picked) {
                        if (hypot(c.p.x - p2.p.x, c.p.y - p2.p.y) < sep) { far_enough = false; break; }
                    }
                    if (far_enough) {
                        picked.push_back(c);
                        if (picked.size() >= 6) break;
                    }
                }
                if (!picked.empty()) {
                    os << "\nПериод-6 точки (Ω1, по центрам ячеек; топ-6 по |f^6(p)-p|):\n";
                    for (size_t i=0;i<picked.size();++i) {
                        os << i+1 << ") area="<<picked[i].area<<", p=("<<picked[i].p.x<<", "<<picked[i].p.y<<")"
                           << ", |f^6(p)-p|="<<picked[i].d << "\n";
                    }
                }
            }
        }
        invariance_report = os.str();
    }
    inline void computeInvariantMeasure(double epsilon = 1e-6, int max_iterations = 1000) {
        cout << "Computing maximum entropy measure..." << endl;
        cout << "Number of areas: " << amount << endl;
        
        if (amount == 0) {
            cout << "No areas to compute measure for" << endl;
            measure_entropy = 0.0;
            lambda_max = 0.0;
            return;
        }
        
        invariant_measure = InvariantMeasure::computeMeasure(graph, areas, epsilon, max_iterations, measure_entropy, lambda_max);
        measure_computed = true;
        
        cout << "Maximum entropy measure computed. Values:" << endl;
        for (size_t i = 0; i < invariant_measure.size() && i < 10; i++) {
            cout << "Area " << i << ": " << invariant_measure[i] << endl;
        }
        if (invariant_measure.size() > 10) {
            cout << "... and " << (invariant_measure.size() - 10) << " more" << endl;
        }
        cout << "Entropy: " << measure_entropy << endl;
        cout << "Maximum eigenvalue: " << lambda_max << endl;
    }
    
    inline void computeAveragingSpectrum() {
        cout << "Computing averaging spectrum..." << endl;
        cout << "Observable function: φ(x,y) = " << custom_observable << endl;
        
        spectrum_intervals.clear();
        spectrum_computed = false;
        
        if (amount == 0) {
            cout << "No areas to compute spectrum for" << endl;
            return;
        }
        
        // Step 1: Find strongly connected components
        TarjanSCC tarjan(graph);
        vector<set<int>> scc_list = tarjan.scc_list;
        
        if (scc_list.empty()) {
            cout << "No strongly connected components found" << endl;
            return;
        }
        
        cout << "Found " << scc_list.size() << " strongly connected component(s)" << endl;
        
        // Step 2: Compute observable weights for each area
        map<int, double> node_weights;
        for (const auto& area : areas) {
            double weight = compute_observable(area);
            node_weights[area.number] = weight;
        }
        
        // Step 3: For each SCC, compute λ_min and λ_max using Romanovsky algorithm
        for (size_t i = 0; i < scc_list.size(); i++) {
            const set<int>& scc = scc_list[i];
            cout << "\nProcessing SCC " << (i + 1) << " with " << scc.size() << " nodes" << endl;
            
            // Find cycle with minimum average
            auto min_result = RomanovskyAlgorithm::findMinCycle(scc, graph, node_weights);
            double lambda_min = min_result.second;
            vector<int> min_cycle = min_result.first;
            
            // Find cycle with maximum average
            auto max_result = RomanovskyAlgorithm::findMaxCycle(scc, graph, node_weights);
            double lambda_max = max_result.second;
            vector<int> max_cycle = max_result.first;
            
            if (min_cycle.empty() || max_cycle.empty()) {
                cout << "Warning: Could not find cycles in SCC " << (i + 1) << endl;
                continue;
            }
            
            cout << "SCC " << (i + 1) << ":" << endl;
            cout << "  λ_min = " << lambda_min << " (cycle length: " << min_cycle.size() << ")" << endl;
            cout << "  λ_max = " << lambda_max << " (cycle length: " << max_cycle.size() << ")" << endl;
            cout << "  Spectrum: [" << lambda_min << ", " << lambda_max << "]" << endl;
            
            spectrum_intervals.push_back({lambda_min, lambda_max});
        }
        
        spectrum_computed = true;
        
        cout << "\n=== Averaging Spectrum Results ===" << endl;
        for (size_t i = 0; i < spectrum_intervals.size(); i++) {
            cout << "SCC " << (i + 1) << ": [" << spectrum_intervals[i].first 
                 << ", " << spectrum_intervals[i].second << "]" << endl;
        }
    }

}
