#include <iostream>
#include <vector>
#include <unordered_map>
#include <string>
#include <cmath>
#include <cstdlib>
#include <cctype>

struct Config {
    std::string system_name = "julia";
    std::unordered_map<std::string, double> params;
    double x0 = -2.0;
    double y0 = -2.0;
    double h  = 0.25;
    int nx = 10;
    int ny = 10;
    int nscan = 1;
    bool active_all = true;
    std::vector<int> active_indices;
};

static double get_param(const std::unordered_map<std::string, double>& p,
                        const std::string& name,
                        double def_value)
{
    auto it = p.find(name);
    if (it == p.end()) return def_value;
    return it->second;
}

static int point_to_cell(double x, double y,
                         double x0, double y0,
                         double h, int nx, int ny)
{
    int ix = static_cast<int>(std::floor((x - x0) / h));
    int iy = static_cast<int>(std::floor((y - y0) / h));
    if (ix < 0 || ix >= nx || iy < 0 || iy >= ny) return -1;
    return iy * nx + ix;
}

static bool parse_config(Config& cfg)
{
    std::string key;
    while (std::cin >> key) {
        if (key == "SYSTEM") {
            std::cin >> cfg.system_name;
        } else if (key == "PARAM") {
            std::string pname;
            double pval;
            if (!(std::cin >> pname >> pval)) return false;
            cfg.params[pname] = pval;
        } else if (key == "X0") {
            std::cin >> cfg.x0;
        } else if (key == "Y0") {
            std::cin >> cfg.y0;
        } else if (key == "H") {
            std::cin >> cfg.h;
        } else if (key == "NX") {
            std::cin >> cfg.nx;
        } else if (key == "NY") {
            std::cin >> cfg.ny;
        } else if (key == "NSCAN") {
            std::cin >> cfg.nscan;
        } else if (key == "ACTIVE") {
            std::string mode;
            if (!(std::cin >> mode)) return false;
            if (mode == "all" || mode == "ALL") {
                cfg.active_all = true;
            } else {
                cfg.active_all = false;
                int n = std::stoi(mode);
                cfg.active_indices.reserve(n);
                for (int i = 0; i < n; ++i) {
                    int idx;
                    if (!(std::cin >> idx)) return false;
                    cfg.active_indices.push_back(idx);
                }
            }
        } else {
            // неизвестный ключ игнорируем
        }
    }
    return true;
}

int main()
{
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);

    Config cfg;
    if (!parse_config(cfg)) {
        std::cerr << "Error: failed to parse config\n";
        return 1;
    }

    const int nx = cfg.nx;
    const int ny = cfg.ny;
    const int n_cells = nx * ny;
    if (nx <= 0 || ny <= 0 || n_cells <= 0) {
        std::cerr << "Error: invalid grid size\n";
        return 1;
    }

    // Список активных ячеек
    std::vector<int> active_indices;
    if (cfg.active_all) {
        active_indices.reserve(n_cells);
        for (int i = 0; i < n_cells; ++i) active_indices.push_back(i);
    } else {
        active_indices = cfg.active_indices;
    }

    if (active_indices.empty()) {
        std::cout << "EDGES 0\n";
        return 0;
    }

    // Определяем систему
    std::string name = cfg.system_name;
    for (char &c : name) {
        c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    }

    int sys_id = 0; // 1=julia, 2=ikeda, 3=henon
    if (name == "julia") {
        sys_id = 1;
    } else if (name == "ikeda") {
        sys_id = 2;
    } else if (name == "henon") {
        sys_id = 3;
    } else {
        std::cerr << "Error: unsupported system '" << cfg.system_name << "'\n";
        return 1;
    }

    double a = get_param(cfg.params, "a", 0.0);
    double b = get_param(cfg.params, "b", 0.0);
    double d = get_param(cfg.params, "d", 0.0);

    double x0 = cfg.x0;
    double y0 = cfg.y0;
    double h  = cfg.h;
    int nscan = (cfg.nscan > 0) ? cfg.nscan : 1;

    int s = static_cast<int>(std::ceil(std::sqrt(static_cast<double>(nscan))));
    if (s < 1) s = 1;
    std::vector<double> offsets(s);
    if (s == 1) {
        offsets[0] = 0.25 * h;
    } else {
        for (int i = 0; i < s; ++i) {
            double t = 0.25 + 0.5 * (static_cast<double>(i) / static_cast<double>(s - 1));
            offsets[i] = t * h;
        }
    }

    std::vector<std::pair<int,int>> edges;
    edges.reserve(static_cast<size_t>(active_indices.size()) * s * s);

    for (int idx : active_indices) {
        if (idx < 0 || idx >= n_cells) continue;
        int iy = idx / nx;
        int ix = idx % nx;
        double base_x = x0 + ix * h;
        double base_y = y0 + iy * h;

        for (double dx : offsets) {
            for (double dy : offsets) {
                double x = base_x + dx;
                double y = base_y + dy;
                double xn = 0.0, yn = 0.0;

                switch (sys_id) {
                    case 1: { // Julia
                        xn = x * x - y * y + a;
                        yn = 2.0 * x * y + b;
                        break;
                    }
                    case 2: { // Ikeda
                        double r2 = x * x + y * y;
                        double t = 0.4 - 6.0 / (1.0 + r2);
                        double ct = std::cos(t);
                        double st = std::sin(t);
                        xn = d + a * (x * ct - y * st);
                        yn = b * (x * st + y * ct);
                        break;
                    }
                    case 3: { // Henon
                        xn = 1.0 - a * x * x + y;
                        yn = b * x;
                        break;
                    }
                    default:
                        break;
                }

                int j = point_to_cell(xn, yn, x0, y0, h, nx, ny);
                if (j >= 0) {
                    edges.emplace_back(idx, j);
                }
            }
        }
    }

    std::cout << "EDGES " << edges.size() << "\n";
    for (const auto& e : edges) {
        std::cout << e.first << " " << e.second << "\n";
    }

    return 0;
}
