#include "DrawWidget3D.h"
#include <QPainter>
#include <QResizeEvent>
#include <QWheelEvent>
#include <QMouseEvent>
#include <QPolygon>
#include <algorithm>
#include <cmath>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

DrawWidget3D::DrawWidget3D(QWidget* parent) : QWidget(parent) {
    setMinimumSize(400, 300);
    setAutoFillBackground(true);
    QPalette pal = palette();
    pal.setColor(QPalette::Window, QColor(255, 255, 255));
    setPalette(pal);
    setMouseTracking(true);
}

void DrawWidget3D::autoFit() {
    if (main::areas.empty()) return;
    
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
        scale = std::min(width() * 0.7, height() * 0.7) / (maxRange * (1 + 2 * margin));
    }
    
    // Center the drawing
    double centerX = (minX + maxX) / 2;
    double centerY = (minY + maxY) / 2;
    offsetX = width() / 2;
    offsetY = height() / 2;
    
    // Calculate Z scale based on measure values
    if (main::measure_computed && !main::invariant_measure.empty()) {
        double maxMeasure = *std::max_element(main::invariant_measure.begin(), main::invariant_measure.end());
        if (maxMeasure > 0) {
            // Scale Z so that max bar height is about 30-40% of the screen height
            double desiredHeight = std::min(width(), height()) * 0.35;
            zScale = desiredHeight / maxMeasure;
        }
    }
}

void DrawWidget3D::resizeEvent(QResizeEvent* event) {
    QWidget::resizeEvent(event);
    autoFit();
}

QColor DrawWidget3D::getMeasureColor(double measure, double maxMeasure) const {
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

DrawWidget3D::Point3D DrawWidget3D::rotatePoint(const Point3D& p) const {
    // Convert degrees to radians
    double rx = rotationX * M_PI / 180.0;
    double ry = rotationY * M_PI / 180.0;
    double rz = rotationZ * M_PI / 180.0;
    
    // Apply rotations: first Z, then Y, then X
    double x = p.x, y = p.y, z = p.z;
    double temp;
    
    // Rotate around Z axis
    temp = x;
    x = x * cos(rz) - y * sin(rz);
    y = temp * sin(rz) + y * cos(rz);
    
    // Rotate around Y axis
    temp = x;
    x = x * cos(ry) + z * sin(ry);
    z = -temp * sin(ry) + z * cos(ry);
    
    // Rotate around X axis
    temp = y;
    y = y * cos(rx) - z * sin(rx);
    z = temp * sin(rx) + z * cos(rx);
    
    return Point3D(x, y, z);
}

QPointF DrawWidget3D::project3D(const Point3D& p) const {
    // Apply rotation
    Point3D rotated = rotatePoint(p);
    
    // Apply zoom
    rotated.x *= zoom;
    rotated.y *= zoom;
    rotated.z *= zoom;
    
    // Simple perspective projection
    double distance = 1000.0; // Distance from camera
    double factor = distance / (distance + rotated.z);
    
    double screenX = offsetX + rotated.x * scale * factor;
    double screenY = offsetY - rotated.y * scale * factor; // Flip Y for screen coordinates
    
    return QPointF(screenX, screenY);
}

void DrawWidget3D::drawBar(QPainter& painter, const Point3D& bottom, const Point3D& top, const QColor& color) const {
    // Calculate bar dimensions
    // bottom and top represent bottom-left-front and top-left-front corners
    // We need to calculate the full bar dimensions
    double dx = std::abs(top.x - bottom.x);
    double dy = std::abs(top.y - bottom.y);
    double dz = top.z - bottom.z;
    
    // Use minimum dimension to ensure square-ish bars
    double minDim = std::min(dx, dy);
    if (minDim > 0) {
        dx = minDim;
        dy = minDim;
    }
    
    // Center the bar
    double centerX = (bottom.x + top.x) / 2.0;
    double centerY = (bottom.y + top.y) / 2.0;
    
    // Bottom face vertices (centered)
    Point3D b1(centerX - dx/2, centerY - dy/2, bottom.z);
    Point3D b2(centerX + dx/2, centerY - dy/2, bottom.z);
    Point3D b3(centerX + dx/2, centerY + dy/2, bottom.z);
    Point3D b4(centerX - dx/2, centerY + dy/2, bottom.z);
    
    // Top face vertices (centered)
    Point3D t1(centerX - dx/2, centerY - dy/2, top.z);
    Point3D t2(centerX + dx/2, centerY - dy/2, top.z);
    Point3D t3(centerX + dx/2, centerY + dy/2, top.z);
    Point3D t4(centerX - dx/2, centerY + dy/2, top.z);
    
    // Project all points
    QPointF pb1 = project3D(b1);
    QPointF pb2 = project3D(b2);
    QPointF pb3 = project3D(b3);
    QPointF pb4 = project3D(b4);
    QPointF pt1 = project3D(t1);
    QPointF pt2 = project3D(t2);
    QPointF pt3 = project3D(t3);
    QPointF pt4 = project3D(t4);
    
    // Draw faces (simplified - draw visible faces)
    QPolygonF polygon;
    
    // Top face
    polygon.clear();
    polygon << pt1 << pt2 << pt3 << pt4;
    QColor topColor = color.lighter(120);
    painter.setBrush(QBrush(topColor));
    painter.setPen(QPen(color.darker(150), 1));
    painter.drawPolygon(polygon);
    
    // Front face
    polygon.clear();
    polygon << pb1 << pb2 << pt2 << pt1;
    painter.setBrush(QBrush(color));
    painter.drawPolygon(polygon);
    
    // Right face
    polygon.clear();
    polygon << pb2 << pb3 << pt3 << pt2;
    QColor rightColor = color.darker(110);
    painter.setBrush(QBrush(rightColor));
    painter.drawPolygon(polygon);
    
    // Left face
    polygon.clear();
    polygon << pb4 << pb1 << pt1 << pt4;
    painter.setBrush(QBrush(rightColor));
    painter.drawPolygon(polygon);
    
    // Back face (lighter)
    polygon.clear();
    polygon << pb3 << pb4 << pt4 << pt3;
    QColor backColor = color.darker(120);
    painter.setBrush(QBrush(backColor));
    painter.drawPolygon(polygon);
}

void DrawWidget3D::paintEvent(QPaintEvent*) {
    QPainter painter(this);
    painter.setRenderHint(QPainter::Antialiasing, true);
    
    if (!main::measure_computed || main::invariant_measure.empty() || main::areas.empty()) {
        // Draw message
        painter.setPen(QColor(255, 255, 255));
        painter.drawText(rect(), Qt::AlignCenter, "Вычислите меру максимальной энтропии для 3D визуализации");
        return;
    }
    
    // Draw grid/plane for reference
    painter.setPen(QPen(QColor(180, 180, 180), 1, Qt::DashLine));
    painter.setBrush(QBrush(QColor(230, 230, 230, 120)));
    
    // Draw a simple grid on the XY plane
    double minX = main::areas.front().A.x, maxX = main::areas.front().B.x;
    double minY = main::areas.front().B.y, maxY = main::areas.front().A.y;
    for (const auto& area : main::areas) {
        minX = std::min(minX, area.A.x);
        maxX = std::max(maxX, area.B.x);
        minY = std::min(minY, area.B.y);
        maxY = std::max(maxY, area.A.y);
    }
    
    // Draw base plane (simplified)
    Point3D plane1(minX, minY, 0);
    Point3D plane2(maxX, minY, 0);
    Point3D plane3(maxX, maxY, 0);
    Point3D plane4(minX, maxY, 0);
    
    QPolygonF planePoly;
    planePoly << project3D(plane1) << project3D(plane2) 
              << project3D(plane3) << project3D(plane4);
    painter.setBrush(QBrush(QColor(240, 240, 240, 180)));
    painter.setPen(QPen(QColor(160, 160, 160), 1));
    painter.drawPolygon(planePoly);
    
    // Get max measure for color scaling
    double maxMeasure = *std::max_element(main::invariant_measure.begin(), main::invariant_measure.end());
    
    // Create mapping from area numbers to measure indices
    std::map<int, int> area_to_index;
    int index = 0;
    for (const auto& area : main::areas) {
        area_to_index[area.number] = index++;
    }
    
    // Draw bars for each area
    for (const auto& area : main::areas) {
        auto it = area_to_index.find(area.number);
        if (it != area_to_index.end() && it->second < static_cast<int>(main::invariant_measure.size())) {
            double measure = main::invariant_measure[it->second];
            if (measure <= 0) continue; // Skip zero measures
            
            // Calculate center of the area
            double centerX = (area.A.x + area.B.x) / 2.0;
            double centerY = (area.A.y + area.B.y) / 2.0;
            double widthX = (area.B.x - area.A.x) * 0.7; // Slightly smaller for spacing
            double widthY = (area.A.y - area.B.y) * 0.7;
            
            // Bottom-left-front corner of bar (on XY plane)
            Point3D bottom(centerX - widthX/2, centerY - widthY/2, 0);
            
            // Top-left-front corner of bar (height proportional to measure)
            double barHeight = measure * zScale;
            Point3D top(centerX - widthX/2, centerY - widthY/2, barHeight);
            
            // Get color based on measure
            QColor color = getMeasureColor(measure, maxMeasure);
            
            // Draw the bar with proper dimensions
            drawBar(painter, bottom, top, color);
        }
    }
    
    // Draw axes labels (optional, can be enhanced)
    painter.setPen(QColor(80, 80, 80));
    QFont font = painter.font();
    font.setPointSize(8);
    painter.setFont(font);
    
    // Draw Z axis indicator
    Point3D zAxisEnd(0, 0, maxMeasure * zScale * 1.1);
    QPointF zEnd = project3D(zAxisEnd);
    painter.drawLine(project3D(Point3D(0, 0, 0)), zEnd);
    painter.drawText(zEnd + QPointF(5, -5), "Z (мера)");
}

void DrawWidget3D::wheelEvent(QWheelEvent* event) {
    double delta = event->angleDelta().y() / 120.0;
    zoom *= (1.0 + delta * 0.1);
    zoom = std::max(0.1, std::min(5.0, zoom)); // Limit zoom
    update();
}

void DrawWidget3D::mousePressEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        lastMousePos = event->pos();
        isDragging = true;
    }
}

void DrawWidget3D::mouseMoveEvent(QMouseEvent* event) {
    if (isDragging && (event->buttons() & Qt::LeftButton)) {
        QPoint delta = event->pos() - lastMousePos;
        rotationY += delta.x() * 0.5;
        rotationX += delta.y() * 0.5;
        lastMousePos = event->pos();
        update();
    }
}

void DrawWidget3D::mouseReleaseEvent(QMouseEvent* event) {
    if (event->button() == Qt::LeftButton) {
        isDragging = false;
    }
}

