#pragma once
#include <QWidget>
#include <QColor>
#include <QPen>
#include <QBrush>
#include <QSpinBox>
#include <QLabel>
#include <QVBoxLayout>
#include <QHBoxLayout>
#include "main.h"

class BaseCellWidget;
class ProjectiveChartWidget;

class DrawProjectiveBundleWidget : public QWidget {
    Q_OBJECT

public:
    explicit DrawProjectiveBundleWidget(QWidget* parent = nullptr);
    void updateVisualization();
    void autoFit();

private slots:
    void onBaseComponentChanged(int baseIndex);
    void onBundleComponentChanged(int bundleIndex);
    void onCellHovered(int areaNumber);
    void onCellClicked(int areaNumber);

private:
    void buildUi();
    void updateBaseCells();
    void updateProjectiveCharts();
    std::set<long long> getNodesForBaseComponent(int baseIndex);
    std::set<long long> getNodesForBundleComponent(int baseIndex, int bundleIndex);
    std::set<long long> getNodesForArea(int areaNumber, int baseIndex, int bundleIndex = -1);

private:
    // Controls
    QVBoxLayout* mainLayout;
    QHBoxLayout* controlsLayout;
    QHBoxLayout* panelsLayout;
    
    QLabel* labelBaseComponent;
    QSpinBox* spinBaseComponent;
    QLabel* labelBundleComponent;
    QSpinBox* spinBundleComponent;
    
    // Panels
    BaseCellWidget* baseCellWidget;
    ProjectiveChartWidget* projectiveChartWidget;
    
    // Current selection
    int currentBaseIndex;
    int currentBundleIndex;
    int hoveredArea;
    
    // Data
    std::set<int> currentBaseCells;
    std::set<long long> currentBundleNodes;
    std::set<long long> highlightedNodes;
};

// Left panel widget for base cells
class BaseCellWidget : public QWidget {
    Q_OBJECT

public:
    explicit BaseCellWidget(QWidget* parent = nullptr);
    void setCells(const std::set<int>& cells);
    void setHighlightedCell(int areaNumber);
    void autoFit();

signals:
    void cellHovered(int areaNumber);
    void cellClicked(int areaNumber);

protected:
    void paintEvent(QPaintEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void leaveEvent(QEvent* event) override;

private:
    int getCellAtPosition(const QPoint& pos);
    void drawCell(QPainter& painter, const main::Area& area, const QColor& color);

private:
    std::set<int> displayedCells;
    int highlightedCell;
    int offsetX;
    int offsetY;
    double scale;
};

// Right panel widget for projective charts
class ProjectiveChartWidget : public QWidget {
    Q_OBJECT

public:
    explicit ProjectiveChartWidget(QWidget* parent = nullptr);
    void setNodes(const std::set<long long>& nodes);
    void setHighlightedNodes(const std::set<long long>& nodes);
    void setBaseComponent(int baseIndex);
    void setBundleComponent(int bundleIndex);
    void autoFit();

protected:
    void paintEvent(QPaintEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;

private:
    void drawSegment(QPainter& painter, int chartNum, const QString& label);
    void computeAndDrawSegmentPoints(QPainter& painter, int chartNum);
    std::vector<double> computeSegmentValues(int chartNum);
    QColor getColorForValue(double value, int chartNum);

private:
    std::set<long long> displayedNodes;
    std::set<long long> highlightedNodes;
    int currentBaseIndex;
    int currentBundleIndex;
    int offsetX;
    int offsetY;
    double scale;
};
