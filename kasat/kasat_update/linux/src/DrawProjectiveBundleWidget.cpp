#include "DrawProjectiveBundleWidget.h"
#include <QPainter>
#include <QResizeEvent>
#include <QMouseEvent>
#include <QVBoxLayout>
#include <QHBoxLayout>
#include <QLabel>
#include <QSpinBox>
#include <QPainterPath>
#include <algorithm>
#include <cmath>

// ============================================================================
// DrawProjectiveBundleWidget - Main container widget
// ============================================================================

DrawProjectiveBundleWidget::DrawProjectiveBundleWidget(QWidget* parent)
    : QWidget(parent)
    , currentBaseIndex(0)
    , currentBundleIndex(-1)
    , hoveredArea(-1)
{
    buildUi();
    setMinimumSize(800, 600);
    setAutoFillBackground(true);
    QPalette pal = palette();
    pal.setColor(QPalette::Window, QColor(245, 245, 245));
    setPalette(pal);
}

void DrawProjectiveBundleWidget::buildUi() {
    mainLayout = new QVBoxLayout(this);
    
    // Controls
    controlsLayout = new QHBoxLayout();
    
    labelBaseComponent = new QLabel("Базовая компонента Ω_i:");
    spinBaseComponent = new QSpinBox();
    spinBaseComponent->setMinimum(0);
    spinBaseComponent->setMaximum(0);
    spinBaseComponent->setValue(0);
    
    labelBundleComponent = new QLabel("Компонента расслоения Ω_{ik}:");
    spinBundleComponent = new QSpinBox();
    spinBundleComponent->setMinimum(-1);
    spinBundleComponent->setMaximum(0);
    spinBundleComponent->setValue(-1);
    spinBundleComponent->setSpecialValueText("Все");
    
    controlsLayout->addWidget(labelBaseComponent);
    controlsLayout->addWidget(spinBaseComponent);
    controlsLayout->addSpacing(20);
    controlsLayout->addWidget(labelBundleComponent);
    controlsLayout->addWidget(spinBundleComponent);
    controlsLayout->addStretch();
    
    // Panels
    panelsLayout = new QHBoxLayout();
    
    baseCellWidget = new BaseCellWidget(this);
    projectiveChartWidget = new ProjectiveChartWidget(this);
    
    panelsLayout->addWidget(baseCellWidget, 1);
    panelsLayout->addWidget(projectiveChartWidget, 1);
    
    mainLayout->addLayout(controlsLayout);
    mainLayout->addLayout(panelsLayout);
    
    // Connect signals
    connect(spinBaseComponent, QOverload<int>::of(&QSpinBox::valueChanged),
            this, &DrawProjectiveBundleWidget::onBaseComponentChanged);
    connect(spinBundleComponent, QOverload<int>::of(&QSpinBox::valueChanged),
            this, &DrawProjectiveBundleWidget::onBundleComponentChanged);
    connect(baseCellWidget, &BaseCellWidget::cellHovered,
            this, &DrawProjectiveBundleWidget::onCellHovered);
    connect(baseCellWidget, &BaseCellWidget::cellClicked,
            this, &DrawProjectiveBundleWidget::onCellClicked);
}

void DrawProjectiveBundleWidget::updateVisualization() {
    // Update spinbox ranges
    if (!main::base_scc_list_last.empty()) {
        spinBaseComponent->setMaximum(static_cast<int>(main::base_scc_list_last.size()) - 1);
        
        auto it = main::omega_bundle_components.find(currentBaseIndex);
        if (it != main::omega_bundle_components.end() && !it->second.empty()) {
            spinBundleComponent->setMaximum(static_cast<int>(it->second.size()) - 1);
        } else {
            spinBundleComponent->setMaximum(0);
        }
    }
    
    updateBaseCells();
    updateProjectiveCharts();
}

void DrawProjectiveBundleWidget::autoFit() {
    baseCellWidget->autoFit();
    projectiveChartWidget->autoFit();
}

void DrawProjectiveBundleWidget::onBaseComponentChanged(int baseIndex) {
    currentBaseIndex = baseIndex;
    currentBundleIndex = -1;
    spinBundleComponent->setValue(-1);
    hoveredArea = -1;
    updateVisualization();
}

void DrawProjectiveBundleWidget::onBundleComponentChanged(int bundleIndex) {
    currentBundleIndex = bundleIndex;
    updateProjectiveCharts();
}

void DrawProjectiveBundleWidget::onCellHovered(int areaNumber) {
    hoveredArea = areaNumber;
    highlightedNodes = getNodesForArea(areaNumber, currentBaseIndex, currentBundleIndex);
    projectiveChartWidget->setHighlightedNodes(highlightedNodes);
    projectiveChartWidget->update();
}

void DrawProjectiveBundleWidget::onCellClicked(int areaNumber) {
    // Could implement persistent selection here
    onCellHovered(areaNumber);
}

void DrawProjectiveBundleWidget::updateBaseCells() {
    if (currentBaseIndex >= 0 && currentBaseIndex < static_cast<int>(main::base_scc_list_last.size())) {
        currentBaseCells = main::base_scc_list_last[currentBaseIndex];
        baseCellWidget->setCells(currentBaseCells);
    } else {
        currentBaseCells.clear();
        baseCellWidget->setCells(currentBaseCells);
    }
}

void DrawProjectiveBundleWidget::updateProjectiveCharts() {
    if (currentBundleIndex >= 0) {
        currentBundleNodes = getNodesForBundleComponent(currentBaseIndex, currentBundleIndex);
    } else {
        currentBundleNodes = getNodesForBaseComponent(currentBaseIndex);
    }
    projectiveChartWidget->setNodes(currentBundleNodes);
    projectiveChartWidget->setBaseComponent(currentBaseIndex);
    projectiveChartWidget->setBundleComponent(currentBundleIndex);
    projectiveChartWidget->update();
}

std::set<long long> DrawProjectiveBundleWidget::getNodesForBaseComponent(int baseIndex) {
    std::set<long long> result;
    auto it = main::omega_bundle_components.find(baseIndex);
    if (it != main::omega_bundle_components.end()) {
        for (const auto& component : it->second) {
            result.insert(component.begin(), component.end());
        }
    }
    return result;
}

std::set<long long> DrawProjectiveBundleWidget::getNodesForBundleComponent(int baseIndex, int bundleIndex) {
    std::set<long long> result;
    auto it = main::omega_bundle_components.find(baseIndex);
    if (it != main::omega_bundle_components.end() && 
        bundleIndex >= 0 && bundleIndex < static_cast<int>(it->second.size())) {
        result = it->second[bundleIndex];
    }
    return result;
}

std::set<long long> DrawProjectiveBundleWidget::getNodesForArea(int areaNumber, int baseIndex, int bundleIndex) {
    std::set<long long> result;
    
    auto it = main::omega_bundle_components.find(baseIndex);
    if (it == main::omega_bundle_components.end()) return result;
    
    const auto& components = it->second;
    int startIdx = (bundleIndex >= 0) ? bundleIndex : 0;
    int endIdx = (bundleIndex >= 0) ? bundleIndex + 1 : static_cast<int>(components.size());
    
    for (int i = startIdx; i < endIdx; ++i) {
        if (i >= static_cast<int>(components.size())) break;
        
        for (long long nodeCode : components[i]) {
            int baseArea = static_cast<int>(nodeCode >> 20);
            if (baseArea == areaNumber) {
                result.insert(nodeCode);
            }
        }
    }
    
    return result;
}

// ============================================================================
// BaseCellWidget - Left panel for base cells
// ============================================================================

BaseCellWidget::BaseCellWidget(QWidget* parent)
    : QWidget(parent)
    , highlightedCell(-1)
    , offsetX(50)
    , offsetY(50)
    , scale(100.0)
{
    setMinimumSize(300, 300);
    setAutoFillBackground(true);
    QPalette pal = palette();
    pal.setColor(QPalette::Window, QColor(255, 255, 255));
    setPalette(pal);
    setMouseTracking(true);
}

void BaseCellWidget::setCells(const std::set<int>& cells) {
    displayedCells = cells;
    highlightedCell = -1;
    update();
}

void BaseCellWidget::setHighlightedCell(int areaNumber) {
    highlightedCell = areaNumber;
    update();
}

void BaseCellWidget::autoFit() {
    if (main::areas.empty() || displayedCells.empty()) return;
    
    // Find bounds of displayed cells
    double minX = 1e9, maxX = -1e9;
    double minY = 1e9, maxY = -1e9;
    
    for (const auto& area : main::areas) {
        if (displayedCells.count(area.number)) {
            minX = std::min(minX, area.A.x);
            maxX = std::max(maxX, area.B.x);
            minY = std::min(minY, area.B.y);
            maxY = std::max(maxY, area.A.y);
        }
    }
    
    if (minX > maxX) return;
    
    // Calculate scale to fit with margin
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

void BaseCellWidget::paintEvent(QPaintEvent*) {
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, false);
    
    // Draw cell outlines only (no fill)
    p.setPen(QPen(QColor(50, 50, 50), 1));
    p.setBrush(Qt::NoBrush);
    
    for (const auto& area : main::areas) {
        if (displayedCells.count(area.number)) {
            drawCell(p, area, QColor(100, 150, 200)); // Color only for highlighted cell
        }
    }
    
    // Highlight selected cell
    if (highlightedCell != -1) {
        for (const auto& area : main::areas) {
            if (area.number == highlightedCell) {
                p.setPen(QPen(QColor(255, 150, 50), 2));
                drawCell(p, area, QColor(255, 150, 50));
                break;
            }
        }
    }
}

void BaseCellWidget::drawCell(QPainter& painter, const main::Area& area, const QColor& color) {
    float x1 = static_cast<float>(area.A.x * scale + offsetX);
    float y1 = static_cast<float>(-area.A.y * scale + offsetY); // Flip Y
    float x2 = static_cast<float>(area.B.x * scale + offsetX);
    float y2 = static_cast<float>(-area.B.y * scale + offsetY); // Flip Y
    
    QRectF rect(x1, y2, x2 - x1, y1 - y2);
    
    // Only use brush for highlighted cell, otherwise no fill
    if (area.number == highlightedCell) {
        QBrush brush(color);
        painter.setBrush(brush);
    } else {
        painter.setBrush(Qt::NoBrush);
    }
    
    painter.drawRect(rect);
}

int BaseCellWidget::getCellAtPosition(const QPoint& pos) {
    double x = (pos.x() - offsetX) / scale;
    double y = -(pos.y() - offsetY) / scale; // Flip Y
    
    for (const auto& area : main::areas) {
        if (displayedCells.count(area.number)) {
            if (x >= area.A.x && x <= area.B.x && y >= area.B.y && y <= area.A.y) {
                return area.number;
            }
        }
    }
    return -1;
}

void BaseCellWidget::mouseMoveEvent(QMouseEvent* event) {
    int area = getCellAtPosition(event->pos());
    if (area != highlightedCell) {
        highlightedCell = area;
        emit cellHovered(area);
        update();
    }
}

void BaseCellWidget::mousePressEvent(QMouseEvent* event) {
    int area = getCellAtPosition(event->pos());
    if (area != -1) {
        emit cellClicked(area);
    }
}

void BaseCellWidget::leaveEvent(QEvent* event) {
    highlightedCell = -1;
    emit cellHovered(-1);
    update();
}

void BaseCellWidget::resizeEvent(QResizeEvent* event) {
    QWidget::resizeEvent(event);
    autoFit();
}

// ============================================================================
// ProjectiveChartWidget - Right panel for projective line
// ============================================================================

ProjectiveChartWidget::ProjectiveChartWidget(QWidget* parent)
    : currentBaseIndex(0)
    , currentBundleIndex(-1)
    , offsetX(50)
    , offsetY(50)
    , scale(100.0)
{
    setMinimumSize(300, 300);
    setAutoFillBackground(true);
    QPalette pal = palette();
    pal.setColor(QPalette::Window, QColor(255, 255, 255));
    setPalette(pal);
}

void ProjectiveChartWidget::setNodes(const std::set<long long>& nodes) {
    displayedNodes = nodes;
    update();
}

void ProjectiveChartWidget::setHighlightedNodes(const std::set<long long>& nodes) {
    highlightedNodes = nodes;
    update();
}

void ProjectiveChartWidget::setBaseComponent(int baseIndex) {
    currentBaseIndex = baseIndex;
    update();
}

void ProjectiveChartWidget::setBundleComponent(int bundleIndex) {
    currentBundleIndex = bundleIndex;
    update();
}

void ProjectiveChartWidget::autoFit() {
    // Two horizontal segments side by side
    double segmentLength = 2.0;  // Each segment represents [-1, 1]
    double spacing = 0.5;
    double totalWidth = 2 * segmentLength + spacing;
    double totalHeight = 0.8;  // Height for segments
    
    double scaleX = width() * 0.95 / totalWidth;
    double scaleY = height() * 0.8 / totalHeight;
    scale = std::min(scaleX, scaleY);
    
    // Position segments to use most of the width
    double leftMargin = 0.02;
    offsetX = static_cast<int>(width() * leftMargin);
    offsetY = static_cast<int>(height() * 0.3);  // Place segments in upper portion
}

void ProjectiveChartWidget::paintEvent(QPaintEvent*) {
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing, true);
    
    // Draw two horizontal segments for 2D case
    drawSegment(p, 1, "Отрезок α (Карта 1)");
    drawSegment(p, 2, "Отрезок β (Карта 2)");
    
    // Draw computed points on segments
    computeAndDrawSegmentPoints(p, 1);
    computeAndDrawSegmentPoints(p, 2);
}

void ProjectiveChartWidget::drawSegment(QPainter& painter, int chartNum, const QString& label) {
    double segmentLength = 2.0;
    double spacing = 0.5;
    double segmentHeight = 0.3;
    
    auto segmentX = [&](int idx){ return (idx == 1 ? 0.0 : (segmentLength + spacing)); };
    
    float x = static_cast<float>(segmentX(chartNum) * scale + offsetX);
    float y = static_cast<float>(offsetY);
    float width = static_cast<float>(segmentLength * scale);
    float height = static_cast<float>(segmentHeight * scale);
    
    // Draw segment line
    painter.setPen(QPen(QColor(50, 50, 50), 3));
    painter.drawLine(QLineF(x, y + height/2, x + width, y + height/2));
    
    // Draw endpoints
    painter.setPen(QPen(QColor(100, 100, 100), 2));
    painter.drawEllipse(QPointF(x, y + height/2), 4, 4);  // -1 point
    painter.drawEllipse(QPointF(x + width, y + height/2), 4, 4);  // +1 point
    
    // Draw labels
    painter.setPen(QPen(QColor(0, 0, 0), 1));
    QFont font = painter.font();
    font.setPointSize(10);
    painter.setFont(font);
    
    // Chart label
    painter.drawText(QRectF(x, y - 25, width, 20), Qt::AlignCenter, label);
    
    // Endpoint labels
    font.setPointSize(8);
    painter.setFont(font);
    painter.drawText(QRectF(x - 15, y + height/2 - 10, 15, 20), Qt::AlignRight, "-1");
    painter.drawText(QRectF(x + width, y + height/2 - 10, 15, 20), Qt::AlignLeft, "+1");
}

void ProjectiveChartWidget::computeAndDrawSegmentPoints(QPainter& painter, int chartNum) {
    auto values = computeSegmentValues(chartNum);
    if (values.empty()) return;
    
    double segmentLength = 2.0;
    double spacing = 0.5;
    double segmentHeight = 0.3;
    
    auto segmentX = [&](int idx){ return (idx == 1 ? 0.0 : (segmentLength + spacing)); };
    
    float segmentLeft = static_cast<float>(segmentX(chartNum) * scale + offsetX);
    float segmentY = static_cast<float>(offsetY);
    float segmentWidth = static_cast<float>(segmentLength * scale);
    
    // Sort values for proper segment division
    std::vector<double> sortedValues = values;
    std::sort(sortedValues.begin(), sortedValues.end());
    
    // Draw segment subdivisions based on computed values
    painter.setPen(QPen(QColor(100, 100, 100), 1));
    for (double value : sortedValues) {
        float posX = segmentLeft + static_cast<float>((value + 1.0) * segmentWidth / 2.0);
        // Draw division line
        painter.drawLine(QLineF(posX, segmentY - 8, posX, segmentY + static_cast<float>(segmentHeight * scale) + 8));
        
        // Draw small tick marks on the segment line
        painter.drawLine(QLineF(posX - 3, segmentY + static_cast<float>(segmentHeight * scale / 2) - 3, 
                                posX + 3, segmentY + static_cast<float>(segmentHeight * scale / 2) - 3));
        painter.drawLine(QLineF(posX - 3, segmentY + static_cast<float>(segmentHeight * scale / 2) + 3, 
                                posX + 3, segmentY + static_cast<float>(segmentHeight * scale / 2) + 3));
    }
    
    // Draw points for values that are in highlighted nodes
    painter.setPen(QPen(QColor(200, 50, 50), 2));
    painter.setBrush(QBrush(QColor(200, 50, 50)));
    
    for (double value : sortedValues) {
        float posX = segmentLeft + static_cast<float>((value + 1.0) * segmentWidth / 2.0);
        float posY = segmentY + static_cast<float>(segmentHeight * scale / 2);
        
        // Draw point as a circle for highlighted values
        painter.drawEllipse(QPointF(posX, posY), 4, 4);
        
        // Draw value label for key points
        if (fabs(value) < 0.05 || fabs(value - 1.0) < 0.05 || fabs(value + 1.0) < 0.05) {
            painter.setPen(QPen(QColor(50, 50, 50), 1));
            QFont font = painter.font();
            font.setPointSize(7);
            painter.setFont(font);
            QString label = QString::number(value, 'f', 3);
            painter.drawText(QRectF(posX - 20, posY + 12, 40, 15), Qt::AlignCenter, label);
            painter.setPen(QPen(QColor(200, 50, 50), 2));
        }
    }
}

std::vector<double> ProjectiveChartWidget::computeSegmentValues(int chartNum) {
    std::vector<double> result;
    
    if (currentBaseIndex < 0 || currentBaseIndex >= static_cast<int>(main::base_scc_list_last.size())) {
        return result;
    }
    
    // Get areas for current base component (Ω₁)
    const auto& baseAreas = main::base_scc_list_last[currentBaseIndex];
    
    // For each area in base component, apply the algorithm to get segment division points
    for (int areaNum : baseAreas) {
        // Get area center for Jacobian computation
        auto areaIt = std::find_if(main::areas.begin(), main::areas.end(), 
                                  [areaNum](const main::Area& a) { return a.number == areaNum; });
        if (areaIt == main::areas.end()) continue;
        
        const main::Area& area = *areaIt;
        double centerX = (area.A.x + area.B.x) / 2.0;
        double centerY = (area.A.y + area.B.y) / 2.0;
        
        // Compute Jacobian at area center
        double J[2][2];
        main::jacobian_at(centerX, centerY, J);
        
        // Apply algorithm: start with direction (1, α) for chart 1 or (β, 1) for chart 2
        std::pair<double,double> direction;
        if (chartNum == 1) {
            // Chart 1 (α): start with direction (1, α), where α varies
            // We'll compute the image of (1, 0) as starting point
            direction = {1.0, 0.0};
        } else {
            // Chart 2 (β): start with direction (β, 1), where β varies  
            // We'll compute the image of (0, 1) as starting point
            direction = {0.0, 1.0};
        }
        
        // Apply Jacobian to direction: w = J * v
        double w1 = J[0][0] * direction.first + J[0][1] * direction.second;
        double w2 = J[1][0] * direction.first + J[1][1] * direction.second;
        
        // Find maximum absolute component and normalize
        double max_abs = std::max(fabs(w1), fabs(w2));
        if (max_abs < 1e-15) continue; // Skip zero vectors
        
        double new_coord;
        int new_chart;
        
        if (fabs(w1) >= fabs(w2)) {
            // New direction in Chart 1: (1, w2/w1)
            new_coord = w2 / w1;
            new_chart = 1;
        } else {
            // New direction in Chart 2: (w1/w2, 1)
            new_coord = w1 / w2;
            new_chart = 2;
        }
        
        // Clamp to [-1, 1] range for segment visualization
        new_coord = std::max(-1.0, std::min(1.0, new_coord));
        
        // Add value if it belongs to current chart (this creates the segment division)
        if (new_chart == chartNum) {
            result.push_back(new_coord);
        }
        
        // Also compute transformations for multiple starting directions to get more division points
        // Sample several directions in the current chart
        int samples_per_chart = 5;
        for (int i = 1; i < samples_per_chart; ++i) {
            double sample_coord = -1.0 + (2.0 * i / samples_per_chart);
            
            if (chartNum == 1) {
                direction = {1.0, sample_coord}; // (1, α)
            } else {
                direction = {sample_coord, 1.0}; // (β, 1)
            }
            
            // Apply Jacobian
            w1 = J[0][0] * direction.first + J[0][1] * direction.second;
            w2 = J[1][0] * direction.first + J[1][1] * direction.second;
            
            max_abs = std::max(fabs(w1), fabs(w2));
            if (max_abs < 1e-15) continue;
            
            if (fabs(w1) >= fabs(w2)) {
                new_coord = w2 / w1;
                new_chart = 1;
            } else {
                new_coord = w1 / w2;
                new_chart = 2;
            }
            
            new_coord = std::max(-1.0, std::min(1.0, new_coord));
            
            if (new_chart == chartNum) {
                result.push_back(new_coord);
            }
        }
    }
    
    // Sort and remove duplicates for cleaner visualization
    std::sort(result.begin(), result.end());
    auto last = std::unique(result.begin(), result.end());
    result.erase(last, result.end());
    
    return result;
}

QColor ProjectiveChartWidget::getColorForValue(double value, int chartNum) {
    // Generate colors based on value and chart
    if (chartNum == 1) {
        // Alpha chart: gradient from blue to red
        double t = (value + 1.0) / 2.0; // Normalize to [0, 1]
        return QColor(
            static_cast<int>(255 * t),
            static_cast<int>(100 * (1 - t)),
            static_cast<int>(255 * (1 - t))
        );
    } else {
        // Beta chart: gradient from green to purple
        double t = (value + 1.0) / 2.0; // Normalize to [0, 1]
        return QColor(
            static_cast<int>(150 * t),
            static_cast<int>(255 * (1 - t)),
            static_cast<int>(150 + 105 * t)
        );
    }
}

void ProjectiveChartWidget::resizeEvent(QResizeEvent* event) {
    QWidget::resizeEvent(event);
    autoFit();
}
