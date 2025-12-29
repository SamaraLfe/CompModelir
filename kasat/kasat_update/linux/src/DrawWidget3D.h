#pragma once
#include <QWidget>
#include <QColor>
#include <QPen>
#include <QBrush>
#include <QPointF>
#include "main.h"

class DrawWidget3D : public QWidget {
    Q_OBJECT
public:
    explicit DrawWidget3D(QWidget* parent = nullptr);

    void autoFit();
    QColor getMeasureColor(double measure, double maxMeasure) const;
    
    // Camera controls
    void setRotationX(double angle) { rotationX = angle; update(); }
    void setRotationY(double angle) { rotationY = angle; update(); }
    void setRotationZ(double angle) { rotationZ = angle; update(); }
    void setZoom(double z) { zoom = z; update(); }
    double getRotationX() const { return rotationX; }
    double getRotationY() const { return rotationY; }
    double getRotationZ() const { return rotationZ; }
    double getZoom() const { return zoom; }

protected:
    void paintEvent(QPaintEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;
    void wheelEvent(QWheelEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;

private:
    struct Point3D {
        double x, y, z;
        Point3D(double x = 0, double y = 0, double z = 0) : x(x), y(y), z(z) {}
    };
    
    QPointF project3D(const Point3D& p) const;
    Point3D rotatePoint(const Point3D& p) const;
    void drawBar(QPainter& painter, const Point3D& bottom, const Point3D& top, const QColor& color) const;
    
    int offsetX = 400;
    int offsetY = 300;
    double scale = 200.0;
    double zScale = 1000.0; // Scale for Z axis to make bars visible
    
    // Camera parameters
    double rotationX = 30.0; // Rotation around X axis (degrees)
    double rotationY = -45.0; // Rotation around Y axis (degrees)
    double rotationZ = 0.0; // Rotation around Z axis (degrees)
    double zoom = 1.0;
    
    // Mouse interaction
    QPoint lastMousePos;
    bool isDragging = false;
};

