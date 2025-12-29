#include "DrawBundleWidget.h"
#include <QPainter>
#include <QResizeEvent>
#include <map>

DrawBundleWidget::DrawBundleWidget(QWidget* parent) : QWidget(parent) {
    setMinimumSize(400, 300);
    setAutoFillBackground(true);
    QPalette pal = palette();
    pal.setColor(QPalette::Window, QColor(255, 255, 255));
    setPalette(pal);
}

void DrawBundleWidget::autoFit() {
    // Two charts side by side, width 2.0 each with spacing 0.3
    double totalWidth = 2.0*2 + 0.3; // two charts + spacing
    double totalHeight = 2.0;
    double scaleX = width()*0.9 / totalWidth;
    double scaleY = height()*0.9 / totalHeight;
    scale = std::min(scaleX, scaleY);
    offsetX = (int)(width()/2 - (totalWidth/2 - 1.0) * scale); // center so that first chart starts near left
    offsetY = (int)(height()/2 - (totalHeight/2 - 1.0) * scale);
}

void DrawBundleWidget::resizeEvent(QResizeEvent* e) {
    QWidget::resizeEvent(e);
    autoFit();
}

void DrawBundleWidget::paintEvent(QPaintEvent*) {
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, false);

    // Draw two P^1 charts: chart 1 (alpha) at x=0, chart 2 (beta) at x=2.3
    double chartW = 2.0, chartH = 2.0, spacing = 0.3;
    auto chartX = [&](int idx){ return (idx==1? 0.0 : (chartW + spacing)); };

    // Borders
    p.setPen(QPen(QColor(200,200,200), 2));
    for (int c=1;c<=2;c++) {
        float x = float(chartX(c) * scale + offsetX);
        float y = float(offsetY);
        p.drawRect(QRectF(x, y, float(chartW*scale), float(chartH*scale)));
    }

    // If no components, nothing to draw
    if (main::omega_bundle_components.empty()) return;

    // Color palette per (baseCompId,k)
    auto colorFor = [](int baseId, int k)->QColor{
        static QColor basePal[] = { QColor(200,0,0), QColor(0,150,0), QColor(0,0,200), QColor(200,100,0), QColor(150,0,150)};
        QColor c = basePal[ baseId % (int)(sizeof(basePal)/sizeof(basePal[0])) ];
        // tweak by k
        if (k%2==1) c = c.lighter(135);
        return c;
    };

    int bins = std::max(2, main::last_dir_bins_used);
    double binW = chartW / bins;

    // For each base component and each Ω_{ik}, mark bins present
    for (const auto &bp : main::omega_bundle_components) {
        int baseId = bp.first;
        const auto &comps = bp.second; // vector of SCCs
        for (size_t k=0; k<comps.size(); ++k) {
            QColor c = colorFor(baseId, (int)k);
            QColor fill = c; fill.setAlpha(120);
            QBrush br(fill);
            p.setBrush(br);
            p.setPen(Qt::NoPen);
            const auto &nodes = comps[k];
            // Build sets of bins per chart
            std::map<int, std::set<int>> binsByChart;
            for (auto code : nodes) {
                int chart = (int)((code >> 16) & 0xF);
                int bin = (int)(code & 0xFFFF);
                binsByChart[chart].insert(bin);
            }
            for (auto &cb : binsByChart) {
                int chart = cb.first; if (chart<1 || chart>2) continue;
                float x0 = float(chartX(chart) * scale + offsetX);
                float y0 = float(offsetY);
                for (int b : cb.second) {
                    double xbin0 = -1.0 + b * (2.0 / bins);
                    // draw full-height vertical stripe for the bin
                    float rx = x0 + float((xbin0 + 1.0) * 0.5 * chartW * scale);
                    float rw = float(binW * scale);
                    // Remove colored rectangles - only draw borders
                }
            }
        }
    }
}
