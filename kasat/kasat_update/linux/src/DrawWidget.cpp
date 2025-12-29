#include "DrawWidget.h"
#include <QPainter>
#include <QResizeEvent>
#include <algorithm>

DrawWidget::DrawWidget(QWidget* parent) : QWidget(parent) {
    setMinimumSize(400, 300);
    setAutoFillBackground(true);
    QPalette pal = palette();
    pal.setColor(QPalette::Window, QColor(255, 255, 255));
    setPalette(pal);
}

void DrawWidget::autoFit() {
    if (main::areas.empty()) return;
    
    if (main::currentMap == main::MapType::Projective) {
        // For projective space: three charts, each [-1,1]x[1,-1] (coord1 horizontal, coord2 vertical inverted)
        // Display them side by side
        double chartSize = 2.0;  // [-1,1] range = 2.0
        double chartSpacing = 0.5;  // Increased spacing for better visibility
        double chartOffset = chartSize + chartSpacing;
        
        // Total width: first chart starts at -1, charts are spaced by chartOffset
        // Last chart ends at: -1 + 2*chartOffset + chartSize
        double totalWidth = 2 * chartOffset + chartSize;
        double totalHeight = chartSize;
        
        // Scale to fit three charts with margins
        double margin = 0.1;
        double availableWidth = width() * 0.9;
        double availableHeight = height() * 0.9;
        
        double scaleX = availableWidth / (totalWidth * (1 + 2 * margin));
        double scaleY = availableHeight / (totalHeight * (1 + 2 * margin));
        scale = std::min(scaleX, scaleY);
        
        // Center the three charts with extra space on the left for axis labels
        // First chart starts at -1, we want some margin on the left for labels
        double leftMargin = 0.5;  // Extra space on left for axis labels
        double centerX = chartOffset;  // Center of charts
        double centerY = 0.0;  // Charts are centered at y=0 in chart coordinates
        // Adjust offsetX to account for left margin
        offsetX = width() / 2 - centerX * scale + leftMargin * scale;
        // For y: chart y=1 should be at top, y=-1 at bottom
        // Add bottom margin for axis labels
        double bottomMargin = 0.3;
        offsetY = height() / 2 - bottomMargin * scale;  // Center vertically with bottom margin
    } else {
        // Original 2D space logic
        // Find bounds of all areas
        double minX = main::areas.front().A.x, maxX = main::areas.front().B.x;
        double minY = main::areas.front().B.y, maxY = main::areas.front().A.y;
        
        for (const auto& area : main::areas) {
            minX = std::min(minX, area.A.x);
            maxX = std::max(maxX, area.B.x);
            minY = std::min(minY, area.B.y);
            maxY = std::max(maxY, area.A.y);
        }
        
        // Calculate scale to fit with some margin
        double margin = 0.1;
        double rangeX = maxX - minX;
        double rangeY = maxY - minY;
        double maxRange = std::max(rangeX, rangeY);
        
        if (maxRange > 0) {
            scale = std::min(width() * 0.8, height() * 0.8) / (maxRange * (1 + 2 * margin));
        }
        
        // Center the drawing
        double centerX = (minX + maxX) / 2;
        double centerY = (minY + maxY) / 2;
        offsetX = width() / 2 - centerX * scale;
        offsetY = height() / 2 + centerY * scale; // + because Y is flipped
    }
}

void DrawWidget::resizeEvent(QResizeEvent* event) {
    QWidget::resizeEvent(event);
    autoFit();
}

QColor DrawWidget::getMeasureColor(double measure, double maxMeasure) const {
    if (maxMeasure <= 0) return QColor(128, 0, 128); // Default purple
    
    // Normalize measure to 0-1 range
    double normalized = measure / maxMeasure;
    
    // Create heat map: blue (low) -> green -> yellow -> red (high)
    int r, g, b;
    if (normalized < 0.25) {
        // Blue to cyan
        r = 0;
        g = static_cast<int>(255 * normalized * 4);
        b = 255;
    } else if (normalized < 0.5) {
        // Cyan to green
        r = 0;
        g = 255;
        b = static_cast<int>(255 * (1 - (normalized - 0.25) * 4));
    } else if (normalized < 0.75) {
        // Green to yellow
        r = static_cast<int>(255 * (normalized - 0.5) * 4);
        g = 255;
        b = 0;
    } else {
        // Yellow to red
        r = 255;
        g = static_cast<int>(255 * (1 - (normalized - 0.75) * 4));
        b = 0;
    }
    
    return QColor(r, g, b);
}

void DrawWidget::paintEvent(QPaintEvent*) {
    QPainter painter(this);
    painter.setRenderHint(QPainter::Antialiasing, false);
    
    if (main::currentMap == main::MapType::Projective) {
        // Draw three charts side by side
        // Each chart is [-1,1]x[-1,1], so we need to offset them
        double chartSize = 2.0;  // Size of each chart
        double chartSpacing = 0.2;  // Spacing between charts
        double chartOffset = chartSize + chartSpacing;  // Distance between chart centers
        
        // Create mapping from area numbers to measure indices
        std::map<int, int> area_to_index;
        if (showMeasure && main::measure_computed && !main::invariant_measure.empty()) {
            int index = 0;
            for (const auto& area : main::areas) {
                area_to_index[area.number] = index++;
            }
        }
        
        double maxMeasure = 0.0;
        if (showMeasure && main::measure_computed && !main::invariant_measure.empty()) {
            maxMeasure = *std::max_element(main::invariant_measure.begin(), main::invariant_measure.end());
        }
        
        // Draw chart borders and labels
        painter.setPen(QPen(QColor(200, 200, 200), 2));
        for (int chart = 1; chart <= 3; chart++) {
            // Calculate chart position: first chart starts at -1, each next is offset by chartOffset
            double chartWorldX = -1.0 + (chart - 1) * chartOffset;
            
            // Draw chart border
            // Chart coordinates: coord1 from -1 to 1 (horizontal), coord2 from 1 (top) to -1 (bottom)
            // Screen: chart coord1=-1 at left, coord1=1 at right
            //         chart coord2=1 at top (screen y = offsetY), coord2=-1 at bottom (screen y = offsetY + chartSize*scale)
            float x = static_cast<float>(chartWorldX * scale + offsetX);
            float y = static_cast<float>(offsetY);  // Top of chart (coord2=1) at offsetY
            float w = static_cast<float>(chartSize * scale);
            float h = static_cast<float>(chartSize * scale);
            painter.drawRect(QRectF(x, y, w, h));
            
            // Draw chart label above the chart
            painter.setPen(QPen(QColor(255, 255, 255), 1));
            painter.drawText(QRectF(x, y - 25, w, 20), Qt::AlignCenter, QString("Chart %1").arg(chart));
            painter.setPen(QPen(QColor(200, 200, 200), 2));
            
            // Draw axis labels
            painter.setPen(QPen(QColor(0, 0, 0), 1));
            QFont font = painter.font();
            font.setPointSize(8);
            painter.setFont(font);
            
            // Bottom axis labels (coord1 values: -1, -0.5, 0.0, 0.5, 1)
            double labelY = y + h + 15;
            for (double coord1 = -1.0; coord1 <= 1.0; coord1 += 0.5) {
                double labelX = x + (coord1 + 1.0) * w / 2.0;
                QString label = QString::number(coord1, 'f', coord1 == 0.0 ? 1 : 1);
                QRectF labelRect(labelX - 20, labelY, 40, 15);
                painter.drawText(labelRect, Qt::AlignCenter, label);
            }
            
            // Left axis labels: show values from -1.0 to 1.0 with step 0.5
            // coord2 in chart goes from 1 (top) to -1 (bottom)
            double labelX_left = x - 35;
            for (double coord2 = 1.0; coord2 >= -1.0; coord2 -= 0.5) {
                double labelY_pos = y + (1.0 - coord2) * h / 2.0;
                QString label = QString::number(coord2, 'f', 1);
                QRectF labelRect(labelX_left, labelY_pos - 7, 30, 15);
                painter.drawText(labelRect, Qt::AlignRight | Qt::AlignVCenter, label);
            }
        }
        
        // Draw areas for each chart
        for (const auto& area : main::areas) {
            if (area.chart < 1 || area.chart > 3) continue;
            
            // Calculate world position: area coordinates are in chart coordinates
            // Chart coordinates: coord1 (horizontal) in [-1,1], coord2 (vertical) in [1,-1] (top to bottom)
            // area.A.x = coord1_min, area.B.x = coord1_max
            // area.A.y = coord2_max (top=1), area.B.y = coord2_min (bottom=-1)
            
            QColor color;
            if (showMeasure && main::measure_computed && !main::invariant_measure.empty()) {
                auto it = area_to_index.find(area.number);
                if (it != area_to_index.end() && it->second < static_cast<int>(main::invariant_measure.size())) {
                    double measure = main::invariant_measure[it->second];
                    color = getMeasureColor(measure, maxMeasure);
                } else {
                    color = QColor(128, 0, 128);
                }
            } else {
                color = QColor(128, 0, 128);
            }
            
            painter.setBrush(QBrush(color));
            painter.setPen(Qt::NoPen);
            
            // Convert chart coordinates to screen coordinates
            // Chart coordinate system:
            // - coord1 (stored in area.A.x, area.B.x): horizontal, from -1 (left) to 1 (right)
            // - coord2 (stored in area.A.y, area.B.y): vertical, from 1 (top) to -1 (bottom)
            // area.A.y = coord2_max (top), area.B.y = coord2_min (bottom)
            // Screen coordinate system: y increases downward
            // We want: chart y=1 (top) -> screen y at top (smaller), chart y=-1 (bottom) -> screen y at bottom (larger)
            
            // Clamp coordinates to chart boundaries [-1, 1] for coord1 and [1, -1] for coord2
            double coord1_min = std::max(-1.0, std::min(1.0, area.A.x));
            double coord1_max = std::max(-1.0, std::min(1.0, area.B.x));
            double coord2_max = std::max(-1.0, std::min(1.0, area.A.y));  // Top (larger value)
            double coord2_min = std::max(-1.0, std::min(1.0, area.B.y));   // Bottom (smaller value)
            
            // Ensure coord2_max >= coord2_min (top >= bottom)
            if (coord2_max < coord2_min) {
                std::swap(coord2_max, coord2_min);
            }
            
            double width = coord1_max - coord1_min;
            double height = coord2_max - coord2_min;  // Positive height
            
            // Calculate chart position in screen coordinates
            // Chart world X: -1.0 for chart 1, -1.0 + chartOffset for chart 2, -1.0 + 2*chartOffset for chart 3
            double chartScreenX = (-1.0 + (area.chart - 1) * chartOffset) * scale + offsetX;
            
            // Horizontal: coord1 goes from -1 (left) to 1 (right) in chart coordinates
            // coord1_min = -1 means left edge of chart, coord1_min = 1 means right edge
            // Screen position: chartScreenX is where chart coord1=-1 is drawn
            // So coord1_min is drawn at: chartScreenX + (coord1_min - (-1.0)) * scale
            float x = static_cast<float>(chartScreenX + (coord1_min + 1.0) * scale);
            
            // Vertical: coord2 goes from 1 (top) to -1 (bottom) in chart coordinates
            // coord2_max = 1 means top edge, coord2_max = -1 means bottom edge
            // Screen position: offsetY is where chart coord2=1 (top) is drawn
            // So coord2_max is drawn at: offsetY + (1.0 - coord2_max) * scale
            float y = static_cast<float>(offsetY + (1.0 - coord2_max) * scale);
            float w = static_cast<float>(width * scale);
            float h = static_cast<float>(height * scale);
            
            // Ensure we don't draw outside chart boundaries
            float chartLeft = static_cast<float>(chartScreenX);
            float chartTop = static_cast<float>(offsetY);
            float chartRight = chartLeft + static_cast<float>(chartSize * scale);
            float chartBottom = chartTop + static_cast<float>(chartSize * scale);
            
            // Clamp drawing rectangle to chart boundaries (ensure areas stay inside squares)
            float drawX = std::max(chartLeft, std::min(chartRight - 1, x));
            float drawY = std::max(chartTop, std::min(chartBottom - 1, y));
            float drawW = std::min(w, chartRight - drawX);
            float drawH = std::min(h, chartBottom - drawY);
            
            if (drawW > 0 && drawH > 0) {
                painter.fillRect(QRectF(drawX, drawY, drawW, drawH), QBrush(color));
            }
        }
    } else {
        // Original 2D space drawing
        if (showMeasure && main::measure_computed && !main::invariant_measure.empty()) {
            // Draw heat map based on invariant measure
            double maxMeasure = *std::max_element(main::invariant_measure.begin(), main::invariant_measure.end());
            
            // Create mapping from area numbers to measure indices
            std::map<int, int> area_to_index;
            int index = 0;
            for (const auto& area : main::areas) {
                area_to_index[area.number] = index++;
            }
            
            for (const auto& area : main::areas) {
                auto it = area_to_index.find(area.number);
                if (it != area_to_index.end() && it->second < static_cast<int>(main::invariant_measure.size())) {
                    double measure = main::invariant_measure[it->second];
                    QColor color = getMeasureColor(measure, maxMeasure);
                    
                    painter.setBrush(QBrush(color));
                    painter.setPen(Qt::NoPen);
                    
                    float x = static_cast<float>(area.A.x * scale + offsetX);
                    float y = static_cast<float>(-area.A.y * scale + offsetY);
                    float width = static_cast<float>((area.B.x - area.A.x) * scale);
                    float height = static_cast<float>((area.A.y - area.B.y) * scale);
                    painter.fillRect(QRectF(x, y, width, height), QBrush(color));
                }
            }
        } else {
            // Draw rectangles colored by base SCC component Ω_i
            painter.setPen(Qt::NoPen);
            auto pickColor = [](int id)->QColor{
                static QColor palette[] = {
                    QColor(128,0,128), QColor(0,128,255), QColor(0,180,0), QColor(255,128,0),
                    QColor(200,0,0), QColor(0,200,200), QColor(150,150,0), QColor(180,0,180)
                };
                if (id < 0) return QColor(128,0,128);
                return palette[id % (int)(sizeof(palette)/sizeof(palette[0]))];
            };
            for (const auto& area : main::areas) {
                int compId = -1;
                auto itc = main::base_area_to_component.find(area.number);
                if (itc != main::base_area_to_component.end()) compId = itc->second;
                QBrush brush(pickColor(compId));
                painter.setBrush(brush);
                float x = static_cast<float>(area.A.x * scale + offsetX);
                float y = static_cast<float>(-area.A.y * scale + offsetY);
                float width = static_cast<float>((area.B.x - area.A.x) * scale);
                float height = static_cast<float>((area.A.y - area.B.y) * scale);
                painter.fillRect(QRectF(x, y, width, height), brush);
            }
        }

        // Overlay invariant directions if computed
        if (main::directions_computed && !main::invariant_directions_by_area.empty()) {
            QPen pen1(QColor(200,0,0)); pen1.setWidth(2);
            QPen pen2(QColor(0,0,200)); pen2.setWidth(2);
            for (const auto& area : main::areas) {
                auto it = main::invariant_directions_by_area.find(area.number);
                if (it == main::invariant_directions_by_area.end()) continue;
                // Center in screen coords
                double cx = 0.5*(area.A.x + area.B.x);
                double cy = 0.5*(area.A.y + area.B.y);
                float sx = static_cast<float>(cx * scale + offsetX);
                float sy = static_cast<float>(-cy * scale + offsetY);
                // Length proportional to cell size
                double len = 0.4 * std::min((area.B.x - area.A.x), (area.A.y - area.B.y)) * scale;
                const auto& dirs = it->second;
                if (!dirs.empty()) {
                    painter.setPen(pen1);
                    double vx = dirs[0].first, vy = dirs[0].second;
                    // screen y inverted
                    QLineF l1(sx - vx*len, sy + vy*len, sx + vx*len, sy - vy*len);
                    painter.drawLine(l1);
                }
                if (dirs.size() > 1) {
                    painter.setPen(pen2);
                    double vx = dirs[1].first, vy = dirs[1].second;
                    QLineF l2(sx - vx*len, sy + vy*len, sx + vx*len, sy - vy*len);
                    painter.drawLine(l2);
                }
            }
        }
    }
}
